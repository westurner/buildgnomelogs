#!/bin/bash
set -x
make test-functional > test_output.log 2>&1
cat test_output.log
