from __future__ import annotations

from typing import Any

import requests


JSON = dict[str, Any] | list[Any]


class CanvasAPIError(RuntimeError):
    """Controlled error for failed Canvas API operations."""


class CanvasAPI:
    """Small Canvas LMS API client focused on the backup workflow."""

    def __init__(
        self,
        canvas_url: str,
        token: str,
        request_timeout: int = 30,
        download_timeout: int = 60,
    ) -> None:
        self.canvas_url = canvas_url.rstrip("/")
        self.api_url = f"{self.canvas_url}/api/v1"
        self.request_timeout = request_timeout
        self.download_timeout = download_timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": "canvas-backup/1.0",
            }
        )

    def get_current_user(self) -> dict[str, Any]:
        data = self.get_json("/users/self/profile")
        if not isinstance(data, dict):
            raise CanvasAPIError("Respuesta inesperada al consultar usuario actual.")
        return data

    def list_active_courses(self) -> list[dict[str, Any]]:
        courses = self.get_paginated(
            "/courses",
            params={
                "enrollment_state": "active",
                "include[]": ["term"],
            },
        )
        return [
            course
            for course in courses
            if isinstance(course, dict) and not course.get("access_restricted_by_date")
        ]

    def get_course(self, course_id: str) -> dict[str, Any]:
        data = self.get_json(f"/courses/{course_id}", params={"include[]": ["term"]})
        if not isinstance(data, dict):
            raise CanvasAPIError(f"Respuesta inesperada para curso {course_id}.")
        return data

    def list_assignments(self, course_id: str) -> list[dict[str, Any]]:
        assignments = self.get_paginated(
            f"/courses/{course_id}/assignments",
            params={
                "order_by": "due_at",
                "include[]": ["submission"],
            },
        )
        return [assignment for assignment in assignments if isinstance(assignment, dict)]

    def get_submission(self, course_id: str, assignment_id: str) -> dict[str, Any]:
        data = self.get_json(
            f"/courses/{course_id}/assignments/{assignment_id}/submissions/self",
            params={
                "include[]": [
                    "submission_comments",
                    "rubric_assessment",
                    "visibility",
                ]
            },
        )
        if not isinstance(data, dict):
            raise CanvasAPIError(f"Respuesta inesperada para entrega {assignment_id}.")
        return data

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> JSON:
        try:
            response = self.session.get(
                self._url(path),
                params=params,
                timeout=self.request_timeout,
            )
        except requests.RequestException as exc:
            raise CanvasAPIError(f"No se pudo conectar con Canvas: {exc}") from exc

        self._raise_for_response(response)

        try:
            return response.json()
        except ValueError as exc:
            raise CanvasAPIError("Canvas respondió, pero no devolvió JSON válido.") from exc

    def get_paginated(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> list[Any]:
        results: list[Any] = []
        next_url: str | None = self._url(path)
        current_params = dict(params or {})
        current_params.setdefault("per_page", 100)

        while next_url:
            try:
                response = self.session.get(
                    next_url,
                    params=current_params,
                    timeout=self.request_timeout,
                )
            except requests.RequestException as exc:
                raise CanvasAPIError(f"No se pudo conectar con Canvas: {exc}") from exc

            self._raise_for_response(response)

            try:
                data = response.json()
            except ValueError as exc:
                raise CanvasAPIError("Canvas respondió, pero no devolvió JSON válido.") from exc

            if isinstance(data, list):
                results.extend(data)
            else:
                results.append(data)

            next_url = self._extract_next_link(response)
            current_params = None  # The next URL already includes query parameters.

        return results

    def download_stream(self, url: str) -> requests.Response:
        try:
            response = self.session.get(
                url,
                stream=True,
                allow_redirects=True,
                timeout=self.download_timeout,
            )
        except requests.RequestException as exc:
            raise CanvasAPIError(f"No se pudo descargar el archivo: {exc}") from exc

        self._raise_for_response(response)
        return response

    def _url(self, path: str) -> str:
        if path.startswith(("http://", "https://")):
            return path

        clean_path = path.lstrip("/")
        if clean_path.startswith("api/v1/"):
            return f"{self.canvas_url}/{clean_path}"

        return f"{self.api_url}/{clean_path}"

    @staticmethod
    def _extract_next_link(response: requests.Response) -> str | None:
        next_link = response.links.get("next", {})
        url = next_link.get("url")
        return str(url) if url else None

    @staticmethod
    def _raise_for_response(response: requests.Response) -> None:
        if response.ok:
            return

        message = response.text[:500].strip()
        if response.status_code == 401:
            raise CanvasAPIError(
                "401 Unauthorized. Revisa que el token esté correcto y vigente."
            )
        if response.status_code == 403:
            raise CanvasAPIError(
                "403 Forbidden. Tu usuario/token no tiene permiso para este recurso."
            )
        if response.status_code == 404:
            raise CanvasAPIError(
                "404 Not Found. Revisa el ID del curso/tarea o tus permisos."
            )

        raise CanvasAPIError(f"HTTP {response.status_code}: {message}")
