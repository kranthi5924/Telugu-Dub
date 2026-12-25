# QuickDub Suite for Windows x64

This directory contains the setup code and launcher. GitHub's source ZIP omits the MithiOffline runtime and model files. Use the complete QuickDub_Suite_Win64.zip package for installation. If you already have that package, its extracted MithiOffline folder belongs beside Setup.exe and must match Runtime.json.

See [installation instructions](README.txt) for Fresh, Pro and the optional legacy Portable update. Pro downloads the verified v1.5.0 installer separately. Models for Pro require separate setup.

Run `python -m unittest test_suite` in this directory to test installer routing and download validation with simulated Windows operations.
