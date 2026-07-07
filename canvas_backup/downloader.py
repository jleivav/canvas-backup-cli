from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tqdm import tqdm

from canvas_backup.api import CanvasAPI, CanvasAPIError
from canvas_backup.utils import course_display_name, ensure_unique_path, safe_name, write_json, write_text

CHUNK_SIZE = 1024 * 64


@dataclass
class BackupStats:
    assignments_seen: int = 0
    assignments_saved: int = 0
    downloaded_files: int = 0
    skipped_files: int = 0
    errors: int = 0

    def merge(self, other: "BackupStats") -> None:
        self.assignments_seen += other.assignments_seen
        self.assignments_saved += other.assignments_saved
        self.downloaded_files += other.downloaded_files
        self.skipped_files += other.skipped_files
        self.errors += other.errors


@dataclass
class DownloadStats:
    downloaded: int = 0
    skipped: int = 0


class CanvasBackupDownloader:
    """Downloads Canvas assignment submissions and related feedback."""

    def __init__(
        self,
        api: CanvasAPI,
        output_dir: Path,
        overwrite: bool = False,
        include_empty: bool = False,
        progress: bool = True,
    ) -> None:
        self.api = api
        self.output_dir = output_dir
        self.overwrite = overwrite
        self.include_empty = include_empty
        self.progress = progress

    def backup_course(self, course_id: str, course: dict[str, Any] | None = None) -> BackupStats:
        if course is None:
            course = self.api.get_course(course_id)

        course_name = course_display_name(course)
        course_dir = self.output_dir / f"{safe_name(course_name)} [{course_id}]"
        course_dir.mkdir(parents=True, exist_ok=True)

        print(f"\nRespaldando curso: {course_name} [{course_id}]")

        assignments = self.api.list_assignments(course_id)
        if not assignments:
            print("No se encontraron tareas en este curso.")
            return BackupStats()

        stats = BackupStats(assignments_seen=len(assignments))

        iterator = tqdm(
            assignments,
            desc="Tareas",
            unit="tarea",
            disable=not self.progress,
        )
        for assignment in iterator:
            try:
                assignment_stats = self._backup_assignment(course_id, course_dir, assignment)
                stats.merge(assignment_stats)
            except CanvasAPIError as exc:
                stats.errors += 1
                assignment_name = assignment.get("name") or assignment.get("id") or "sin nombre"
                print(f"\n⚠ Error en tarea {assignment_name}: {exc}")
            except Exception as exc:
                stats.errors += 1
                assignment_name = assignment.get("name") or assignment.get("id") or "sin nombre"
                print(f"\n⚠ Error inesperado en tarea {assignment_name}: {exc}")

        self._print_summary(stats, course_dir)
        return stats

    def _backup_assignment(
        self,
        course_id: str,
        course_dir: Path,
        assignment: dict[str, Any],
    ) -> BackupStats:
        assignment_id = str(assignment["id"])
        assignment_name = assignment.get("name") or f"assignment_{assignment_id}"
        submission = self.api.get_submission(course_id, assignment_id)

        submission_attachments = _as_list(submission.get("attachments"))
        comments = _as_list(submission.get("submission_comments"))
        feedback_attachments = _collect_comment_attachments(comments)

        has_backup_content = bool(
            submission_attachments
            or feedback_attachments
            or comments
            or self.include_empty
        )
        if not has_backup_content:
            return BackupStats(assignments_seen=0)

        assignment_dir = course_dir / f"{safe_name(assignment_name)} [{assignment_id}]"
        assignment_dir.mkdir(parents=True, exist_ok=True)

        write_json(
            assignment_dir / "metadata.json",
            self._build_metadata(assignment, submission, submission_attachments, feedback_attachments, comments),
        )
        self._write_feedback(assignment_dir, comments)

        submission_stats = self._download_attachments(
            attachments=submission_attachments,
            target_dir=assignment_dir / "my_submission_files",
        )
        feedback_stats = self._download_attachments(
            attachments=feedback_attachments,
            target_dir=assignment_dir / "feedback_files",
        )

        return BackupStats(
            assignments_seen=0,
            assignments_saved=1,
            downloaded_files=submission_stats.downloaded + feedback_stats.downloaded,
            skipped_files=submission_stats.skipped + feedback_stats.skipped,
        )

    def _download_attachments(
        self,
        attachments: list[dict[str, Any]],
        target_dir: Path,
    ) -> DownloadStats:
        stats = DownloadStats()

        if not attachments:
            return stats

        target_dir.mkdir(parents=True, exist_ok=True)

        for attachment in attachments:
            url = attachment.get("url")
            if not isinstance(url, str) or not url:
                continue

            filename = _attachment_filename(attachment)
            target_path = target_dir / safe_name(filename)

            if target_path.exists() and not self.overwrite:
                stats.skipped += 1
                continue

            if not self.overwrite:
                target_path = ensure_unique_path(target_path)

            self._download_file(url=url, target_path=target_path)
            stats.downloaded += 1

        return stats

    def _download_file(self, url: str, target_path: Path) -> None:
        temp_path = target_path.with_name(f"{target_path.name}.part")

        try:
            with self.api.download_stream(url) as response:
                total = int(response.headers.get("Content-Length", 0))
                with temp_path.open("wb") as file:
                    if total > 0:
                        with tqdm(
                            total=total,
                            unit="B",
                            unit_scale=True,
                            desc=target_path.name[:35],
                            leave=False,
                            disable=not self.progress,
                        ) as bar:
                            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                                if chunk:
                                    file.write(chunk)
                                    bar.update(len(chunk))
                    else:
                        for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                            if chunk:
                                file.write(chunk)

            temp_path.replace(target_path)
        except Exception:
            if temp_path.exists():
                temp_path.unlink()
            raise

    @staticmethod
    def _write_feedback(assignment_dir: Path, comments: list[dict[str, Any]]) -> None:
        if not comments:
            return

        chunks = []
        for index, comment in enumerate(comments, start=1):
            author = comment.get("author_name") or "Sin autor"
            created_at = comment.get("created_at") or "Sin fecha"
            body = comment.get("comment") or ""
            chunks.append(
                f"[Comentario {index}]\n"
                f"Autor: {author}\n"
                f"Fecha: {created_at}\n\n"
                f"{body}\n"
            )

        write_text(assignment_dir / "feedback.txt", "\n---\n\n".join(chunks))

    @staticmethod
    def _build_metadata(
        assignment: dict[str, Any],
        submission: dict[str, Any],
        submission_attachments: list[dict[str, Any]],
        feedback_attachments: list[dict[str, Any]],
        comments: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "assignment": {
                "id": assignment.get("id"),
                "name": assignment.get("name"),
                "due_at": assignment.get("due_at"),
                "points_possible": assignment.get("points_possible"),
                "html_url": assignment.get("html_url"),
                "submission_types": assignment.get("submission_types"),
            },
            "submission": {
                "id": submission.get("id"),
                "workflow_state": submission.get("workflow_state"),
                "submitted_at": submission.get("submitted_at"),
                "grade": submission.get("grade"),
                "score": submission.get("score"),
                "attempt": submission.get("attempt"),
                "late": submission.get("late"),
                "missing": submission.get("missing"),
                "seconds_late": submission.get("seconds_late"),
                "submission_type": submission.get("submission_type"),
            },
            "submission_files": [_attachment_metadata(a) for a in submission_attachments],
            "feedback_files": [_attachment_metadata(a) for a in feedback_attachments],
            "comments": [
                {
                    "author_name": c.get("author_name"),
                    "created_at": c.get("created_at"),
                    "comment": c.get("comment"),
                }
                for c in comments
            ],
        }

    @staticmethod
    def _print_summary(stats: BackupStats, course_dir: Path) -> None:
        print("\nResumen:")
        print(f"- Tareas revisadas: {stats.assignments_seen}")
        print(f"- Tareas respaldadas: {stats.assignments_saved}")
        print(f"- Archivos descargados: {stats.downloaded_files}")
        print(f"- Archivos omitidos porque ya existían: {stats.skipped_files}")
        print(f"- Tareas con error: {stats.errors}")
        print(f"- Carpeta: {course_dir.resolve()}")


def _collect_comment_attachments(comments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    attachments: list[dict[str, Any]] = []
    for comment in comments:
        attachments.extend(_as_list(comment.get("attachments")))
    return attachments


def _attachment_filename(attachment: dict[str, Any]) -> str:
    return str(
        attachment.get("filename")
        or attachment.get("display_name")
        or f"file_{attachment.get('id', 'unknown')}"
    )


def _attachment_metadata(attachment: dict[str, Any]) -> dict[str, Any]:
    """Return safe metadata. Do not persist private/signed download URLs."""
    return {
        "id": attachment.get("id"),
        "filename": attachment.get("filename"),
        "display_name": attachment.get("display_name"),
        "content_type": attachment.get("content-type"),
        "size": attachment.get("size"),
        "created_at": attachment.get("created_at"),
        "updated_at": attachment.get("updated_at"),
    }


def _as_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
