
# Python Docker Pipeline

A simple Python pipeline project using Python 3.15+
with a virtual environment and Docker support.

## Features

- Python 3.15+ environment
- Virtual environment support
- Dockerfile configuration
- One-command pipeline execution
- Simple pipeline execution stub

## Prerequisites

- Python 3.11 or higher
- Git
- Docker Desktop (optional for local execution)

## Project Structure

python-docker-pipeline/
│
├── pipeline.py
├── requirements.txt
├── Dockerfile
├── README.md
├── run.bat
└── .gitignore

## Setup Instructions

Clone the repository:

    git clone https://github.com/Ari1952004/python-docker-pipeline.git

Navigate into the project:

    cd python-docker-pipeline

Create a virtual environment:

    python -m venv .venv

Activate the environment:

    .\.venv\Scripts\Activate.ps1

Install dependencies:

    pip install -r requirements.txt

## Run the Pipeline

    python pipeline.py

Or execute:

    .\run.bat

## Docker Execution

Build the Docker image:

    docker build -t python-docker-pipeline .

Run the container:

    docker run --rm python-docker-pipeline

## Expected Output

Pipeline execution started...

Pipeline execution completed successfully!

## Team Responsibilities
## The project responsibilities have been distributed among the following team members:

Nitin Pawar: Data Loader and Data Checks

Ariharapandi M: Dashboard Development

Shikha Gupta: Data Warehouse and Measures

Rashmi: Report Generation

All team members have agreed upon their respective responsibilities.
