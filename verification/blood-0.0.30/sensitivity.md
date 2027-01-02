# How much does one round matter?

Each round pairs Bloody Java with both controls. **All six** is the median of the six paired percentage changes used in the main report. **Five at a time** shows the lowest and highest medians after leaving out each round in turn. **Direction holds** means the five-round results are either all positive or all negative before rounding.

Lower tick times and resident memory are better. Higher sprint throughput is better. These ranges describe sensitivity to individual rounds. They are not confidence intervals. Small differences can still reflect noise, and the same systematic bias could affect every round. All trials remain in the main results.

## Average tick time

| Java | Server | Control | All six | Five at a time | Direction holds |
| --- | --- | --- | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | +333.8% | +332.1% to +335.5% | Yes |
| 8 | 1.16.5 | Matched | -7.8% | -11.9% to -3.7% | Yes |
| 11 | 1.16.5 | Temurin | +295.1% | +284.6% to +305.6% | Yes |
| 11 | 1.16.5 | Matched | -4.6% | -4.7% to -4.5% | Yes |
| 16 | 1.16.5 | Temurin | +211.2% | +208.5% to +213.9% | Yes |
| 16 | 1.16.5 | Matched | -4.4% | -7.6% to -1.3% | Yes |
| 21 | 1.16.5 | Temurin | +167.3% | +166.4% to +168.2% | Yes |
| 21 | 1.16.5 | Matched | -14.2% | -14.3% to -14.1% | Yes |
| 25 | 1.16.5 | Temurin | +176.5% | +167.9% to +185.0% | Yes |
| 25 | 1.16.5 | Matched | -20.1% | -20.6% to -19.6% | Yes |
| 16 | 1.17.1 | Temurin | +325.6% | +321.4% to +329.8% | Yes |
| 16 | 1.17.1 | Matched | -3.0% | -3.7% to -2.2% | Yes |
| 21 | 1.21.11 | Temurin | +144.1% | +142.7% to +145.5% | Yes |
| 21 | 1.21.11 | Matched | +4.1% | +1.1% to +7.0% | Yes |
| 25 | 26.4.1 | Temurin | +141.9% | +131.0% to +152.8% | Yes |
| 25 | 26.4.1 | Matched | +15.7% | +15.2% to +16.1% | Yes |

## Resident memory

| Java | Server | Control | All six | Five at a time | Direction holds |
| --- | --- | --- | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | -32.7% | -32.8% to -32.6% | Yes |
| 8 | 1.16.5 | Matched | +0.4% | -0.2% to +1.0% | No |
| 11 | 1.16.5 | Temurin | -50.0% | -50.5% to -49.5% | Yes |
| 11 | 1.16.5 | Matched | +0.2% | +0.2% to +0.2% | Yes |
| 16 | 1.16.5 | Temurin | -52.2% | -52.3% to -52.1% | Yes |
| 16 | 1.16.5 | Matched | +2.8% | +2.2% to +3.4% | Yes |
| 21 | 1.16.5 | Temurin | -49.8% | -50.3% to -49.3% | Yes |
| 21 | 1.16.5 | Matched | -0.6% | -0.9% to -0.3% | Yes |
| 25 | 1.16.5 | Temurin | -47.8% | -48.7% to -47.0% | Yes |
| 25 | 1.16.5 | Matched | +3.1% | +1.4% to +4.9% | Yes |
| 16 | 1.17.1 | Temurin | -41.0% | -41.3% to -40.6% | Yes |
| 16 | 1.17.1 | Matched | -0.6% | -0.8% to -0.5% | Yes |
| 21 | 1.21.11 | Temurin | -30.8% | -31.3% to -30.4% | Yes |
| 21 | 1.21.11 | Matched | -0.2% | -0.3% to -0.1% | Yes |
| 25 | 26.4.1 | Temurin | -31.8% | -31.8% to -31.7% | Yes |
| 25 | 26.4.1 | Matched | +0.9% | +0.5% to +1.3% | Yes |

## Uncapped sprint throughput

| Java | Server | Control | All six | Five at a time | Direction holds |
| --- | --- | --- | ---: | ---: | ---: |
| 21 | 1.21.11 | Temurin | -64.5% | -64.5% to -64.4% | Yes |
| 21 | 1.21.11 | Matched | -8.6% | -11.1% to -6.1% | Yes |
| 25 | 26.4.1 | Temurin | -68.6% | -68.9% to -68.3% | Yes |
| 25 | 26.4.1 | Matched | -16.4% | -16.6% to -16.2% | Yes |

## Activity on sibling CPU threads

These are medians of the busy percentages on the other hardware threads of the four physical cores during measured ticks. Other work can compete for resources. No score was adjusted or excluded according to this measurement.

| Java | Server | Temurin | Matched | Bloody |
| --- | --- | ---: | ---: | ---: |
| 8 | 1.16.5 | 13.3% | 23.9% | 14.3% |
| 11 | 1.16.5 | 15.0% | 12.0% | 10.7% |
| 16 | 1.16.5 | 16.5% | 11.1% | 16.6% |
| 21 | 1.16.5 | 11.2% | 12.1% | 14.4% |
| 25 | 1.16.5 | 11.8% | 15.1% | 14.2% |
| 16 | 1.17.1 | 16.4% | 21.2% | 19.1% |
| 21 | 1.21.11 | 10.3% | 20.1% | 7.4% |
| 25 | 26.4.1 | 11.8% | 12.9% | 15.8% |

## Possible thermal throttling

For this check only, omit all three runs in a round if a thermal counter increase could overlap any one of them. The normal and sprint phases are checked separately. Only affected pairings and metrics are shown. Each column gives the paired median change for Bloody Java against the named control. Counter timing alone cannot establish that the JVM was throttled.

| Java | Server | Omit | Metric | Stock, all | Stock, kept | Matched, all | Matched, kept |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 16 | 1.16.5 | 4 | Tick time | +211.2% | +213.9% | -4.4% | -1.3% |
| 16 | 1.16.5 | 4 | RSS | -52.2% | -52.3% | +2.8% | +2.2% |
| 25 | 1.16.5 | 5 | Tick time | +176.5% | +185.0% | -20.1% | -20.6% |
| 25 | 1.16.5 | 5 | RSS | -47.8% | -48.7% | +3.1% | +1.4% |
| 21 | 1.21.11 | 6 | Tick time | +144.1% | +142.7% | +4.1% | +1.1% |
| 21 | 1.21.11 | 6 | RSS | -30.8% | -31.3% | -0.2% | -0.3% |
