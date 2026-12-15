# Backtest report: generic_cash_account_2024-03-01_2024-03-31_0aa333c33123

- Config hash: `0aa333c33123`  ·  code: `cc9bba7`
- Period: 2024-03-01 to 2024-03-31  ·  feed: sip  ·  account: generic_cash_account
- Stock-days selected: 399

## Caveats (read first)
- Simulated fills. 1-minute bars can't show intrabar order, so an entry bar that also touches the stop counts as a loss.
- Survivorship: limited to symbols Alpaca's asset list still contains (active + inactive). Some delisted names may be missing.
- ETFs/funds are excluded by a name heuristic, which is imperfect.
- Rules tagged UNVERIFIED in config.py come from secondary summaries of the paper and may differ from it.
- Past results don't predict future results. This is research, not a recommendation.

## Summary

| run | trades | win_rate | expectancy_R_net | expectancy_R_95ci | profit_factor | total_pnl_$ | total_costs_$ | end_equity_$ | cagr | sharpe | max_drawdown | pct_size_limited_by_buying_power | gfv_count |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| orb_slip1x_long_cash | 43 | 0.140 | -0.240 | [-1.132, 0.960] | 0.998 | -0.356 | 10.395 | 1999.644 | 0.089 | 0.421 | -0.072 | 0.860 | 0 |
| orb_slip1x_short_paper | 49 | 0.082 | -0.547 | [-1.321, 0.539] | 0.594 | -135.968 | 19.600 | 1864.032 | -0.534 | -2.506 | -0.128 | 0.816 | 0 |
| orb_slip2x_long_cash | 44 | 0.091 | -0.849 | [-1.661, 0.248] | 0.808 | -44.707 | 10.199 | 1955.293 | -0.168 | -0.449 | -0.090 | 0.864 | 0 |
| orb_slip2x_short_paper | 50 | 0.060 | -0.850 | [-1.609, 0.173] | 0.498 | -195.652 | 18.711 | 1804.348 | -0.683 | -3.780 | -0.149 | 0.820 | 0 |
| null_slip1x_long_cash | 41 | 0.073 | -0.540 | [-1.334, 0.603] | 0.164 | -143.843 | 7.434 | 1856.157 | -0.591 | -15.364 | -0.068 | 0.927 | 0 |
| null_slip1x_short_paper | 40 | 0.150 | 0.634 | [-0.971, 2.853] | 1.728 | 119.798 | 10.997 | 2119.798 | 1.255 | 2.263 | -0.041 | 0.850 | 0 |
| null_slip2x_long_cash | 42 | 0.095 | -0.721 | [-1.552, 0.465] | 0.127 | -179.819 | 7.315 | 1820.181 | -0.676 | -19.080 | -0.086 | 0.929 | 0 |
| null_slip2x_short_paper | 36 | 0.111 | -0.404 | [-1.487, 1.148] | 1.394 | 78.261 | 10.997 | 2078.261 | 0.780 | 1.656 | -0.055 | 0.833 | 0 |

## Breakdowns (orb, 1x slippage)

### orb_slip1x_long_cash by side

```
      trades  win_rate  expectancy_R_net  pnl_$
side                                           
long      43     0.140            -0.240 -0.356
```

### orb_slip1x_long_cash by year

```
      trades  win_rate  expectancy_R_net  pnl_$
year                                           
2024      43     0.140            -0.240 -0.356
```

### orb_slip1x_long_cash by exit_reason

```
                trades  win_rate  expectancy_R_net    pnl_$
exit_reason                                                
close                6     1.000             7.097  196.289
stop                10     0.000            -1.558  -31.037
stop_entry_bar      25     0.000            -1.351 -158.050
stop_gap             2     0.000            -1.771   -7.558
```

### orb_slip1x_short_paper by side

```
       trades  win_rate  expectancy_R_net    pnl_$
side                                              
short      49     0.082            -0.547 -135.968
```

### orb_slip1x_short_paper by year

```
      trades  win_rate  expectancy_R_net    pnl_$
year                                             
2024      49     0.082            -0.547 -135.968
```

### orb_slip1x_short_paper by exit_reason

```
                trades  win_rate  expectancy_R_net    pnl_$
exit_reason                                                
close                7     0.571             4.611  189.618
stop                15     0.000            -1.493 -128.488
stop_entry_bar      27     0.000            -1.359 -197.098
```

## Skipped trades

- orb_slip1x_long_cash: {'no_buying_power': 121, 'max_trades_per_day': 26}
- orb_slip1x_short_paper: {'no_buying_power': 51, 'max_trades_per_day': 38}
- orb_slip2x_long_cash: {'no_buying_power': 120, 'max_trades_per_day': 26}
- orb_slip2x_short_paper: {'no_buying_power': 49, 'max_trades_per_day': 39}
- null_slip1x_long_cash: {'no_buying_power': 169, 'max_trades_per_day': 26}
- null_slip1x_short_paper: {'no_buying_power': 99, 'max_trades_per_day': 24}
- null_slip2x_long_cash: {'no_buying_power': 171, 'max_trades_per_day': 23}
- null_slip2x_short_paper: {'no_buying_power': 114, 'max_trades_per_day': 13}