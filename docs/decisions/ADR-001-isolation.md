# ADR-001: Isolated Code Execution Boundary

- **Status**: Accepted
- **Context**: An autonomous engineering platform executes generated tests and builds from untrusted inputs. Running arbitrary code on the API host or mounting `/var/run/docker.sock` inside the API container exposes host secrets and credentials.
- **Decision**: Separate execution into `workers/execution_worker` authenticated by `X-Worker-Token`. Run containers with `--user 10001:10001`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--network=none`, `--read-only`, CPU/RAM/PID caps, and strict timeouts. Never fall back to host execution when Docker is unavailable.
- **Consequences**: Local setups without a running Docker daemon safely report `status="unavailable"` with setup instructions instead of executing untrusted code. Public multi-tenant hosting still requires microVM isolation (Firecracker/Kata/gVisor).
