# Subtitle Extractor Local for Windows

Local web application for extracting subtitles from supported platform URLs or uploaded media files. This package is designed for Windows and already includes the local speech recognition model, bundled FFmpeg binaries, and the project `.env` configuration.

## Features

- Extract subtitles from platform URLs such as Douyin, Xiaohongshu, Bilibili, and YouTube
- Upload local audio or video files for transcription
- Generate both plain text transcripts and SRT subtitles
- Store extraction history with restore support from the trash view
- Run fully on the local machine with the bundled `faster-whisper` model

## Supported Platform

- Windows

## Included Structure

- `backend/`: FastAPI backend and processing pipeline
- `frontend/`: Gradio web interface
- `models/`: bundled local ASR model files
- `tools/ffmpeg/bin/`: bundled FFmpeg executables
- `init.bat`: creates `.venv` and installs dependencies
- `start.bat`: starts the local launcher
- `.env`: default runtime configuration preserved from the source package

## Requirements

- Python 3 installed on the target machine
- Windows with permission to run local batch scripts

## First Run

1. Run `init.bat`
2. Run `start.bat`

If `.venv` does not exist yet, `start.bat` will automatically run the initialization step first.

## How It Works

1. `start.bat` launches `launcher.py`
2. The launcher verifies bundled FFmpeg and starts the FastAPI backend
3. The launcher starts the Gradio frontend and opens the local web UI
4. Submitted URLs or uploaded files are processed locally into transcript text and SRT output

## Important Notes

- FFmpeg is bundled under `tools/ffmpeg/bin`
- The repository copy preserves the existing `.env` file by design
- The packaged folder includes local runtime assets, so deleting the folder also removes the bundled FFmpeg and model files
