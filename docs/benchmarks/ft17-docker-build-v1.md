# FT17 Linux build baseline

25 December 2026 · Docker 20.10.21 · Compose v2.12.2

GitHub Actions run 51805693879 completed the regression job in 35 s.
The downloaded JUnit report listed 137 tests, 135 passes and two expected
skips (test_live and test_live_ft17). The separate native live run passed 137/137.

| Image | Earlier deployment | Local FT17 v1 | New image ID |
| --- | ---: | ---: | --- |
| API | 13.3 GB | 1.49 GB | d509411e9f8a |
| UI | 504 MB | 553 MB | 2d27a774bc90 |

Docker reported 336.8 s for the build and the shell measured 337.98 s overall.
The build staged BGE revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a
and completed an offline CPU embedding check. The API image was about 88.8%
smaller. The UI grew by about 49 MB. The versions package different workloads.
The comparison excludes host Ollama, its model files, shared layers and volumes.
These figures describe reported image sizes, not reclaimed disk space or speed.

## Runtime acceptance procedure

Stop native API and UI processes. Leave Ollama running on the host. From the
repository root run `bash deploy/ft17/accept.sh` with the pilot stopped.
It checks both HTTP services and runs the 14-case API suite twice, recreating
only the ft17local Compose stack between checks. It preserves the named volume,
verifies reuse in a new container and leaves the second stack running.
Reports are stored outside the repository under ~/LangGraph-Experiments/docker.
After a failure inspect logs before stopping the stack. Check Streamlit manually
for the Base comparison and both Qwen review examples. HTTP reachability alone
does not establish correct Streamlit rendering or successful model inference.
