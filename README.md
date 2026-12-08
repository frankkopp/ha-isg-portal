# ISG Portal

Read-only Home Assistant custom integration for the web portal ("Servicewelt") of the
Tecalor / Stiebel Eltron Internet Service Gateway (ISG web).

It provides values that the ISG Modbus interface does not expose (e.g. evaporator and
condenser temperature, ventilation heat-exchanger defrost status, daily energy counters
with Wh resolution, basic settings) and is meant to run alongside the Modbus integration
[`pail23/stiebel_eltron_isg`](https://github.com/pail23/stiebel_eltron_isg).

Status: under development. Tested only with a Tecalor THZ 403 SOL (controller software 439,
ISG 12.6.6.0).

The integration never writes to the ISG: apart from the login form it only issues GET requests.
