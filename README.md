# Canvas Backup

Canvas Backup is a Python command-line tool that archives Canvas LMS submissions and feedback locally.

It uses the official Canvas API, a personal access token, and local `.env` configuration to download submitted files, teacher feedback attachments, comments, grades, and assignment metadata into an organized folder structure.

> Built for students who want a clean local archive of their university work without downloading each assignment manually.

## Tech stack

Python 3.10+, Canvas REST API, Requests, python-dotenv, and tqdm.

## Features

- Back up submissions from one Canvas course.
- Back up submissions from all active courses.
- Download files submitted by the student.
- Download feedback files attached by teachers.
- Save teacher comments in `feedback.txt`.
- Save assignment/submission metadata in `metadata.json`.
- Skip already downloaded files by default.
- Optional overwrite mode.
- Optional interactive menu.
- Safe `.env`-based token handling.

## Quick start

### Requirements

- Python 3.10+
- Canvas LMS account
- Canvas personal access token

### Installation

Clone or download the project, then open the folder in your terminal or PyCharm.

Create and activate a virtual environment:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### Configuration

Copy `.env.example` as `.env`.

Windows PowerShell:

```powershell
copy .env.example .env
```

macOS/Linux:

```bash
cp .env.example .env
```

Edit `.env`:

```env
CANVAS_URL=https://canvas.unab.cl
CANVAS_TOKEN=your_canvas_token_here
DEFAULT_COURSE_ID=206875
DOWNLOAD_DIR=downloads
REQUEST_TIMEOUT=30
DOWNLOAD_TIMEOUT=60
```

#### Token safety

Your Canvas token works like a password for the API.

Never:

- commit `.env`;
- paste the token in public chats;
- include downloaded metadata in public repositories without reviewing it first.

If your token is exposed, revoke or regenerate it immediately from Canvas settings.

### Usage

Test authentication:

```bash
python main.py --whoami
```

List active courses:

```bash
python main.py --list-courses
```

Back up the default course configured in `.env`:

```bash
python main.py
```

Back up a specific course:

```bash
python main.py --course 206875
```

Back up all active courses:

```bash
python main.py --all-courses
```

Open the interactive menu:

```bash
python main.py --interactive
```

Overwrite existing files:

```bash
python main.py --course 206875 --overwrite
```

Create metadata even for assignments without files or feedback:

```bash
python main.py --course 206875 --include-empty
```

Disable progress bars:

```bash
python main.py --course 206875 --no-progress
```

## Project structure

```text
canvas-backup/
├── canvas_backup/
│   ├── __init__.py
│   ├── api.py          # Canvas API client
│   ├── cli.py          # Command-line interface and menu
│   ├── config.py       # .env loading and validation
│   ├── downloader.py   # Backup/download workflow
│   └── utils.py        # File/path helpers
├── .env.example
├── .gitignore
├── LICENSE
├── main.py
├── README.md
└── requirements.txt
```

### Output structure

```text
downloads/
└── Course name [206875]/
    └── Assignment name [123456]/
        ├── my_submission_files/
        │   └── submitted_file.pdf
        ├── feedback_files/
        │   └── teacher_feedback.pdf
        ├── feedback.txt
        └── metadata.json
```

## Design notes

The project intentionally keeps the architecture simple:

- `api.py` only talks to Canvas.
- `downloader.py` handles the backup workflow.
- `cli.py` handles user interaction.
- `config.py` centralizes environment configuration.
- `utils.py` contains reusable helpers.

This avoids overengineering while keeping the code easy to extend.

## Roadmap

Possible future improvements:

- Export grades and submission status to CSV.
- Download course files published by teachers.
- Add automated tests for path sanitization and metadata generation.
- Add packaging support for `pipx` installation.
- Add a richer terminal UI.

## License

MIT License.
