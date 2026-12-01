# Tax Coin billing (PoC)

## Owner-specified

- Message cost: **100** Tax Coins
- Free grant: **400** once per account (4 billable messages)
- Pro allocation: **4000** (40 billable messages)
- Development coupon: `BATAX100` = 100% off Pro when `ENABLE_DEVELOPMENT_COUPONS=true`

## Development assumptions

- No automatic renewal / expiry
- First Free→Pro upgrade **sets** available balance to the Pro allocation (auditable), does not stack remaining free coins
- Charge only for `ANSWERED` / substantive `PARTIAL_EVIDENCE`
- Release reservation on abstention / errors / invalid citations
- No real payment gateway; nonzero payable orders fail with Persian payment-unavailable message

Tax Coins are not cryptocurrency and are not OpenRouter tokens.
