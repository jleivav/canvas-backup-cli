from __future__ import annotations

import argparse
from pathlib import Path

from canvas_backup.api import CanvasAPI, CanvasAPIError
from canvas_backup.config import Settings
from canvas_backup.downloader import BackupStats, CanvasBackupDownloader
from canvas_backup.utils import course_display_name, positive_int


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Descarga tus entregas de tareas desde Canvas LMS."
    )
    parser.add_argument(
        "--whoami",
        action="store_true",
        help="Prueba el token mostrando el usuario autenticado.",
    )
    parser.add_argument(
        "--list-courses",
        action="store_true",
        help="Lista los cursos activos disponibles para tu usuario.",
    )
    parser.add_argument(
        "--course",
        type=str,
        help="ID del curso Canvas a respaldar. Ejemplo: 206875.",
    )
    parser.add_argument(
        "--all-courses",
        action="store_true",
        help="Descarga entregas de todos los cursos activos.",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Abre un menú interactivo para elegir qué hacer.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Carpeta de salida. Por defecto usa DOWNLOAD_DIR o downloads.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Vuelve a descargar archivos aunque ya existan.",
    )
    parser.add_argument(
        "--include-empty",
        action="store_true",
        help="Crea metadata incluso para tareas sin archivos ni feedback.",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Desactiva barras de progreso. Útil para logs o CI.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    settings = Settings.from_env()
    errors = settings.validate()

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    api = CanvasAPI(
        canvas_url=settings.canvas_url,
        token=settings.canvas_token,
        request_timeout=settings.request_timeout,
        download_timeout=settings.download_timeout,
    )
    downloader = CanvasBackupDownloader(
        api=api,
        output_dir=args.output or settings.download_dir,
        overwrite=args.overwrite,
        include_empty=args.include_empty,
        progress=not args.no_progress,
    )

    try:
        return _dispatch(args, settings, api, downloader)
    except CanvasAPIError as exc:
        print(f"ERROR Canvas API: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nCancelado por el usuario.")
        return 130
    except Exception as exc:
        print(f"ERROR inesperado: {exc}")
        return 1


def _dispatch(
    args: argparse.Namespace,
    settings: Settings,
    api: CanvasAPI,
    downloader: CanvasBackupDownloader,
) -> int:
    if args.whoami:
        return _print_current_user(api)

    if args.list_courses:
        return _print_courses(api)

    if args.interactive:
        return _interactive_menu(api, downloader)

    if args.all_courses:
        return _backup_all_courses(api, downloader)

    course_id = args.course or settings.default_course_id
    if not course_id:
        print("ERROR: Debes indicar --course 206875 o definir DEFAULT_COURSE_ID en .env.")
        print("También puedes usar --interactive para elegir desde un menú.")
        return 1

    downloader.backup_course(course_id=course_id)
    return 0


def _print_current_user(api: CanvasAPI) -> int:
    profile = api.get_current_user()
    print("Conexión OK.")
    print(f"Usuario: {profile.get('name') or profile.get('short_name') or 'desconocido'}")
    print(f"ID: {profile.get('id', 'desconocido')}")
    return 0


def _print_courses(api: CanvasAPI) -> int:
    courses = api.list_active_courses()
    if not courses:
        print("No se encontraron cursos activos.")
        return 0

    print("\nCursos activos encontrados:\n")
    for course in courses:
        print(f"- {course.get('id')}: {course_display_name(course)}")
    return 0


def _backup_all_courses(api: CanvasAPI, downloader: CanvasBackupDownloader) -> int:
    courses = api.list_active_courses()
    if not courses:
        print("No se encontraron cursos activos.")
        return 0

    total_stats = BackupStats()
    for course in courses:
        stats = downloader.backup_course(course_id=str(course["id"]), course=course)
        total_stats.merge(stats)

    print("\nResumen global:")
    print(f"- Cursos revisados: {len(courses)}")
    print(f"- Tareas revisadas: {total_stats.assignments_seen}")
    print(f"- Tareas respaldadas: {total_stats.assignments_saved}")
    print(f"- Archivos descargados: {total_stats.downloaded_files}")
    print(f"- Archivos omitidos: {total_stats.skipped_files}")
    print(f"- Errores: {total_stats.errors}")
    return 0


def _interactive_menu(api: CanvasAPI, downloader: CanvasBackupDownloader) -> int:
    while True:
        print("\nCanvas Backup")
        print("1) Probar conexión")
        print("2) Listar cursos")
        print("3) Descargar un curso")
        print("4) Descargar todos los cursos")
        print("5) Salir")

        option = input("\nSeleccione una opción: ").strip()

        if option == "1":
            _print_current_user(api)
        elif option == "2":
            _print_courses(api)
        elif option == "3":
            _backup_course_from_menu(api, downloader)
        elif option == "4":
            _backup_all_courses(api, downloader)
        elif option == "5":
            print("Listo.")
            return 0
        else:
            print("Opción inválida.")


def _backup_course_from_menu(api: CanvasAPI, downloader: CanvasBackupDownloader) -> None:
    courses = api.list_active_courses()
    if not courses:
        print("No se encontraron cursos activos.")
        return

    print("\nCursos disponibles:\n")
    for index, course in enumerate(courses, start=1):
        print(f"{index}) {course_display_name(course)} [{course.get('id')}] ")

    selected = positive_int(input("\nNúmero del curso: ").strip())
    if selected is None or selected > len(courses):
        print("Selección inválida.")
        return

    course = courses[selected - 1]
    downloader.backup_course(course_id=str(course["id"]), course=course)
