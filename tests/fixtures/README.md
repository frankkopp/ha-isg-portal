# Test fixtures

Pages of the ISG web portal ("Servicewelt"), captured read-only (GET requests plus the login form)
from a Tecalor THZ 403 SOL (controller software 439) with ISG web 12.6.6.0. See `capture.json` for
the capture time.

- `login.html`: page served without a valid session (login form)
- `page_<s>.html`: page `?s=<s>` with commas replaced by underscores, e.g. `page_4_0_2.html` = `?s=4,0,2`

Redacted before committing: session token (`0123456789abc`), user name (`user`), MAC address
(`00:00:5E:00:53:01`, documentation range), private IP addresses (`192.0.2.10`) and the values of
the network/proxy input fields on page 5,0. Everything else is unchanged.
