set -e
uv run orb backtest --start 2019-01-01 --end 2022-12-31 --account generic_cash_account
uv run orb backtest --start 2019-01-01 --end 2022-12-31 --account paper_replication
echo ALL_DONE
