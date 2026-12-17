@echo off
REM One-time: creates the public repo wxrjm/CWG-Graphics, uploads this folder, turns on the web page, runs the first render.
REM Needs Git and the GitHub CLI (gh) installed and signed in:  gh auth login
cd /d "%~dp0"
if not exist .github\workflows mkdir .github\workflows
copy /Y cwg-graphics.workflow.yml .github\workflows\cwg-graphics.yml
if not exist .git (
  git init -b main
)
git add -A
git commit -m "CWG Graphics" 
gh repo create wxrjm/CWG-Graphics --public --source=. --remote=origin --push --description "Carolina Weather Group graphics"
gh api -X POST repos/wxrjm/CWG-Graphics/pages -f build_type=workflow
gh workflow run "CWG Graphics" --repo wxrjm/CWG-Graphics
echo.
echo Done. First render takes ~10 minutes. View it at:
echo   https://wxrjm.github.io/CWG-Graphics/
pause
