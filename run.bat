
@echo off

echo Running Data Pipeline...

python pipeline.py

if errorlevel 1 (
    echo Pipeline execution failed.
    exit /b 1
)

echo Pipeline execution finished successfully.
exit /b 0
