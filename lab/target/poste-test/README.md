# E8 test workstation

E8 creates the Debian 13 client on Podman network `unforest-src` with IP `10.50.0.31`, DNS `10.50.0.20` and a 256 MiB memory limit. The container idles between checks. Kerberos authentication and SMB directory listings run via `podman exec`.

The generated configurations live in `lab/agents/executeur/out/E8/`. PAM sessions, autofs and CIFS mounts are for a real Linux workstation.
