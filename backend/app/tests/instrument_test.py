from ingestion.instruments import build_instruments, load_instruments

from collections import Counter

items = build_instruments()
print(Counter(i["type"] for i in items))
print(sum("NIFTY50" in i["baskets"] for i in items), "in Nifty 50")
for i in items:
    if i["type"] == "equity_etf":
        print(i["symbol"], "|", i["name"])

##SUCCESSFULLY CFREATED THE INSTRUMENTS.JSON FILE 
