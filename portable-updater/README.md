# QuickDub Portable Saffron updater source

This folder is for the existing portable edition only. The managed Windows setup and its signed updates are separate.

For a runnable package, extract the MithiOffline directory from QuickDub_Portable_Setup.zip beside Install.cmd. The runtime and model binaries are excluded from Git. Runtime.json records their expected hashes. From this directory, verify the files with Python 3.12 before packaging.

```sh
python -B -c "import install; install.verify_runtime(install.here / 'MithiOffline')"
python -B -m unittest discover -s Tests
```

Tests use NumPy, SoundFile and FFmpeg. See README.txt for installation, rollback and testing limitations.
