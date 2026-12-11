# Data

Public or synthetic data only. Raw data files are not committed: `.gitignore` ignores everything in this folder except this README and `download_data.py`.

To fetch the data a project needs:

```bash
python data/download_data.py
```

Add each new source to `SOURCES` in `download_data.py` with its URL and license, and name the source in the project's README.
