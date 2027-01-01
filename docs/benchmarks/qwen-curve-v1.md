# Repeated training batch through 30 updates

| Updates | Valid | Exact | Correct stops | Exact comparisons |
|---:|---:|---:|---:|---:|
| 0 | 5/8 | 2/8 | 0/3 | 1/2 |
| 10 | 7/8 | 4/8 | 0/3 | 2/2 |
| 20 | 8/8 | 4/8 | 0/3 | 1/2 |
| 30 | 8/8 | 6/8 | 3/3 | 0/2 |

Step 10 generated the same answers as the earlier ten-update run despite
small differences in losses. At step 30 both legitimate comparisons received
unsupported. Mean training loss fell from 0.93762 to 0.02923. Loss was measured
before each optimizer update with the correct preceding tokens. Exact calls
were generated after updates. This run saved no adapter and measured no validation loss.

The 30 updates took 666.532 seconds excluding evaluation. GPU temperature peaked
at 89 °C. Of 140 samples at or above 95% utilisation, 134 reached at least 87 °C.
Clock limits were not logged, so the cause of the slowdown remains uncertain.

## Matched loss audit

Use evaluation.plan_loss on the separate one-epoch pilot. The module uses
the same prompt mask and includes the assistant end token on both splits.
Example mean matches the pilot's equal weighting per prompt. Token mean weights
longer calls more. Compare each split before and after enabling the adapter.
A widening gap warrants investigation, especially if validation loss rises.
Two evaluations alone cannot establish a trend. Track both losses and generated
case outcomes at each epoch in future experiments. Keep test cases sealed.
