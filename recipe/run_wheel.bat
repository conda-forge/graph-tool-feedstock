@echo on

:: Converts the installed package into a wheel for pip, and tests it (see
:: wheels/run_win.py). The wheel is written next to the conda packages, in a
:: folder that is stored with them ("win-*", see
:: .scripts/create_conda_build_artifacts.bat), but it is not uploaded.
python wheels\run_win.py "%PKG_VERSION%" "%CONDA_BLD_PATH%\win-wheels" test
if not errorlevel 1 exit /b 0

:: If the wheel fails, only the builds of pull requests do, but not the release
:: of the conda packages
if "%IS_PR_BUILD%" == "True" exit /b 1
exit /b 0
