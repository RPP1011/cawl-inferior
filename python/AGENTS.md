# Installed launcher

`pyproject.toml` maps `python/cawl` to the public package and `src/` to its private runtime. `cawl.main` launches the real solver in an isolated interpreter process so existing absolute imports resolve from the solver directory. Keep session behavior in `src/solve.py`.

Use a virtual environment with setuptools 77 or newer. From the checkout run `python3 -m pip install -e . --no-build-isolation`. Test `cawl` and `python3 -m cawl` from outside the checkout with the same JSON Lines as `python3 -BS src/solve.py`. Also check a built wheel when adding packages or assets. Update the explicit package and data lists in `pyproject.toml` when required. Exclude local databases, archives, generated stores and test data from the wheel.
