# Notebooks

| Notebook | Use it to | Time |
|---|---|---|
| [01_check_your_dataset.ipynb](01_check_your_dataset.ipynb) | check a whole file of addresses and decide what to do with it | about a minute on the 1,500-row sample; R1 reads about 750 rows a second |
| [02_try_an_address.ipynb](02_try_an_address.ipynb) | type one address and see how R1 reads it, and what each setting changes | seconds |

Both open in Colab with no install (the button is at the top of each). Run on your own
computer, nothing leaves it; in Colab your file goes to Google's servers.

`sample_addresses.csv` is synthetic: 1,500 made-up addresses from the project's generator
(seed 11), laid out like a typical export. No real address is in it.

`build/` holds the scripts that write and run the notebooks, so their outputs always come from
the current code:

```bash
uv run python notebooks/build/make_sample_file.py         # sample_addresses.csv
uv run python notebooks/build/build_check_your_dataset.py # 01
uv run python notebooks/build/build_try_an_address.py     # 02
```

Exports from notebook 01 go to `my_results/`, which git ignores.
