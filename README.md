# polymarket-perps-recorder
Records Polymarket Perps public market data (tickers every 5 min, order-book spread and depth for the 20 most liquid markets) using a scheduled GitHub Action, and commits the daily CSVs to `data/`. Read-only public endpoints, no keys, no login. Smoke test: Actions > record > Run workflow with minutes = 3.
