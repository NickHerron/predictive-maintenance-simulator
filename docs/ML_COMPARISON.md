# Optional machine-learning comparison

Isolation Forest did not beat the statistical baseline on the same held-out cases. The product detector remains the interpretable rules.

- Baseline case recall: 1.000
- Baseline healthy inspect/stop window rate: 0.0018
- Isolation Forest case recall: 0.984
- Isolation Forest healthy flag window rate: 0.0221
- Isolation Forest median delay: 0 minutes
- Beat the baseline: no
- Shipped as the product detector: no

## Limits

- The forest never trained on evaluation seeds 101, 202, or 303.
- Training and testing still share the same injected fault mechanisms, so this is not field accuracy.
- A higher recall with a worse false-alarm rate does not count as beating the baseline.
