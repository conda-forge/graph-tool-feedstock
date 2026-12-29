@echo on

:: The build runs in the bash of MSYS2, with the compiler and the libraries of
:: Windows (see build_win.sh). The paths are given as C:/..., and must not be
:: converted by MSYS2.
set "MSYSTEM=MINGW64"
set "MSYS2_PATH_TYPE=inherit"
set "MSYS2_ARG_CONV_EXCL=*"
set "CHERE_INVOKING=1"

copy "%RECIPE_DIR%\build_win.sh" .
if errorlevel 1 exit 1

:: TEMPORARY: a trial that goes on after failures, with the probes in trial/
bash "%RECIPE_DIR%\trial\trial.sh"
if errorlevel 1 exit 1
