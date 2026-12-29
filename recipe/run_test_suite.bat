@echo on

:: Runs the whole test suite of graph-tool (see run_test_suite.sh)
cd test
if errorlevel 1 exit 1

set "OMP_WAIT_POLICY=passive"
set "GT_TEST_PROFILE=ci"

python -m pytest -n %NUMBER_OF_PROCESSORS% --threads=1,2 --slow
if errorlevel 1 exit 1
