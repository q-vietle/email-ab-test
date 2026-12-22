# Data sources

**E-mail experiment.** Kevin Hillstrom, [MineThatData E-Mail Analytics and Data Mining Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html), 2008. 64,000 customers of a real retailer who had bought within the past year. The same file is on Kaggle. `src/fetch_hillstrom.py` downloads a copy at a fixed GitHub commit and checks its SHA-256. A second independent copy has identical content.

**Browsing data.** OTTO, [Recommender Systems Dataset](https://github.com/otto-de/recsys-dataset), CC BY 4.0. `src/fetch_otto.py` downloads the first 448 MiB of the training file. `src/otto_journey.py` follows 1,219,623 users who were active in the first 24 hours.

The two sources describe different companies and are not joined. Raw files stay out of git.
