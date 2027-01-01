# Project, soft PLC and OPC UA by script

Everything here is **proven** on CODESYS V3.5 SP22 Patch 1 (3.5.22.10, 64 bit, ScriptEngine 4.2.0.0) with CODESYS Control Win V3 x64,
unless a line says otherwise. The names are those of the script API inside CODESYS.

## Installation

- Check the setup file first: `Get-AuthenticodeSignature` must say `Valid` and name CODESYS Development GmbH.
- Silent: `<setup>.exe /s /v"/qn /norestart /l*v <log>"`. It took 34 minutes, exit code 0, no restart asked. The log stays empty while the
  prerequisites install. Start it once and wait; look for the running setup before you start anything again.
- It brings CODESYS, the CODESYS Installer, the gateway, Control Win as a Windows service (start type manual) and CodeMeter.
- `APInstaller.CLI.exe --discoverAddOnUpdates --location "<install>\CODESYS" --updateMode All --outputfile <file>` lists newer add-ons
  without an account, about 1 s. The location is the folder `CODESYS` below the installation; run it as the desktop user.
- Install one: `APInstaller.CLI.exe --installAddOn --location "<install>\CODESYS" --id <package id> --version <version> --updateMode None`, with CODESYS
  closed. Proven with IIoT Libraries SL 1.13.2.0 (its id is `874f560e-abf9-4e8c-8c4b-7247fe4258d8;IIoT Libraries SL`) and CODESYS BACnet 2.0.0.0
  (`c1bc50e0-e80f-4568-b642-4c7d2d827529`): about 2 minutes each, no account, no question, no restart. The packages have a price; installing is not a licence.
- Not proven: `--downloadAddOn`, a download alone. Every tried form of `--packageIds` was read as an empty id.

## Running a script

```
CODESYS.exe --profile="CODESYS V3.5 SP22 Patch 1" --noUI --runscript="C:\work\job.py"
```

- No window, no account, no licence question, but a logged-on desktop session is needed (`virtual-machine.md`).
- Every start takes 8 to 40 s. One CODESYS at a time. End the script with `system.exit()`. `scripts/cds.sh` avoids the starts: a script
  that loops around `system.delay(100)` takes jobs as files, and the project stays open between them.
- The process gives no useful exit code: the script writes its own result file.
- A question that nobody sees holds the process for ever. Start it with a time limit and end it after that. Known cause: `close()` on a
  changed project; save first.

## Project from nothing

1. `projects.create(path, True)`, then `pr.add('Device', device_id)` with an id from `device_repository.get_all_devices(...)`.
2. `app.create_task_configuration()`, `create_task('MainTask')`, `task.pous.add('PLC_PRG')`. Without a task the build fails with misleading
   messages ("Unexpected token '}'", "iotaskmap").
3. Library: take the object from `librarymanager.get_all_libraries(False)` and call `lm.add_placeholder('Standard', lib)`.
   `add_library('<text>')` accepts the text and does not resolve it.
   **A project keeps the version it was made with**, also when a newer one is installed: `r.effective_resolution` of the reference tells it, and `library('<name>')` in a job prints it. A test that
   shall prove a new library needs a new project, or the version checked first. `scripts/stamp.py` writes the version in use, the date and a checksum of the loaded sources at the top of a result file. A record counts only when it is of the loaded build and not older than the load. That time is taken from a local file, to the minute, and no record carries it: from shipped records a reader can check the build, not the second half.
   Names that ST refuses for a variable, upper or lower case: `S`, `R`, `ST` (so also `sT`), `Add`, `By`. The messages do not say so.
4. `app.create_pou(name, PouType.Program)`, `app.create_gvl(name)`, then `textual_declaration.replace(...)`, `textual_implementation.replace(...)`.

`find()` returns a list. Another program cannot write a program's own `VAR`: put what others write into a global list.

## A library by script

`make_library(folder, name, version, visu=None)` in `cdslib.py`; example `examples/devlib`. Proven, faceplates inside the library included.

- `projects.create('<name>.library', True)` makes a library project; `create_pou`, `create_dut`, `create_visualobject` and `get_library_manager` are
  then calls of the project itself. `get_project_info()` takes `title`, `company`, `version` (a tuple) and `default_namespace`.
- `check_all_pool_objects()` checks everything, also what nobody calls; its messages are read like those of a build. Checked with a planted error.
- `save_as_compiled_library(path)`, then `librarymanager.install_library(path, repository, True)`. The repository must be given; `None` fails.
- A project that has the library open already: make it new, or open it again, after the library was installed anew. Only "make it new" was tried.

## Retained variables

Measured over a restart of the service of Control Win:

- `VAR_INPUT RETAIN`, `VAR_OUTPUT RETAIN` and `VAR RETAIN` inside a function block work, also in a compiled library, with the instance in a plain list.
- **A start value in the declaration of the instance wins over the retained value at every restart**: `fb : FB_X := (nMode := 2)`. Set such pins once
  in the program, behind a `BOOL` in a `VAR_GLOBAL RETAIN` list.
- **The trend recorder stores zeros for the variables of an instance that has `RETAIN` pins**, also for its plain outputs, without an error; OPC UA
  and pages read them right. Shown by adding one retained pin to a block that recorded well. Record a copy in a plain global variable.
- An instance in a `VAR_GLOBAL RETAIN` list keeps everything, timers and edges too.
- A full download clears them. Control Win writes them when its service stops in order; a power cut was not tried.
- **An instance with one `RETAIN` variable lies in the retain memory as a whole**, with all its plain variables (Control Win: about 256 KB). Large arrays
  and test records belong outside such a block. "Out of retain memory" though it should fit: many incremental builds have split that memory;
  `app.clean()` before the build cures it, `load()` does so.
- **OPC UA serves the inner variables of a block too**, those of a compiled library included, once the list with the instance has the attribute
  `symbol`. A NaN, an infinity or 3E38 written there can stay for good, e.g. in an integral or a filter. Every comparison with a NaN is FALSE: `X < lo OR X > hi` does not see it as a
  fault, `NOT (X >= lo AND X <= hi)` does; write each range check of a sensor that way and test it with a NaN. Check each number that a block remembers by its bits at every call, and pass fixed
  numbers to an inner block at every call, not once in its declaration. Test: browse all REAL and LREAL below an instance and write each of them
  (as `confroom` (example, not published yet) does).
- **What adds up small steps needs an LREAL memory**: slow filters, integrals, delays, totals. In REAL the step falls below the last digit and the value stands still. Measured: a filter of 900 s
  stops 0.04 degC short of its input at a cycle of 10 ms and 0.86 at 1 ms; an integral with 3600 s added nothing for an error of 0.5. A test that runs faster than real time does not show
  it, because its steps are larger: call the block alone many times in one task cycle, with the real cycle time as its input (`examples/dh-ex2/slow_tests.py`).

## Online change

`cds.sh change <sources>`, then `cds.sh change <page.py>` for each changed page: the PLC goes on, every variable that stays keeps its value, retained or not. Measured with Control Win:

- **It needs the project as it was loaded last**, with its `.compileinfo` file. `cds.sh new` or a build after `app.clean()` ends that; then only a full download is left.
- **Retained memory must hold the old and the new version of a changed variable.** An array of retained blocks that got one element more was refused ("C103 Out of retain
  memory"), although the message showed a larger gap than the array. Give such arrays spare places from the start and change only the number in use.
  Above 4 kB CODESYS left about a sixth of that memory free at a download (`load` prints it), so a new version of a library block with retained pins is refused in most projects. What worked: a retained
  spare array in the program from the download on, with `{attribute 'linkalways'}` (an unused list is left out of the program), removed by an online change of its own just before.
- **Do not let a large page grow.** A page of 486 elements that got 26 more was refused every time with "C184 No online change possible"; drawn again with as many elements
  as before it was accepted. The part that grows as a page of its own, shown in a Frame, went through. The reason is not known: 2.0 MB of free data in place of 0.9
  memory did not help. `cds.sh load` prints the free memory ("memory: ... free in one piece"; about 30 % of what is in use, fixed by the device description).
- A global variable that no code uses gets no memory.
- **Prove an online change on a program that was loaded fresh** (`new`, `load`): a refused trial leaves the new page in the project, and a later `load`
  can take it along; the change that is then accepted proves little.
- **A page may change, its object must stay.** Dialogs deleted and made again, or the login page imported again, were refused with "Login failed..." and no
  reason. So was one change with the blocks and four pages at once, though each of them alone was accepted: go in steps. `change` leaves the login page alone and sets `KEEP = True`: empty a page and draw it again, do not remove it.
- Plain variables keep their old value although the start value in the declaration is new. `{attribute 'init_on_onlchange'}` directly above a variable gives it the new one.
- `OnlineChangeOption.Try` falls back to a full download without asking: the PLC stands and the retained values are gone. Use `Force`.
- Not usable as names of objects, parameters, variables or members of a structure (case does not matter): `R`, `S`, `ST`, `STN`, `LT`, `LN`, `AT`, `Sub`, `Sel`,
  `Time`. There is no `FLOOR`: `TRUNC` gives a DINT.
- **ST ignores case**: a method input `TS` hides a block variable `tS`, without a warning.

## Tests in plant time

Example `examples/pumpstn`. Give every block its time step as an input (`TS`) and use no `TON`: the program then runs its passes of 0.5 s in a loop, up to 40 ms
in a cycle, until a time that the test sets. Measured: 7200 s of one station in 0.4 s, five days of a chain of three in 22 s. Several copies of the
block under test let eight test clients run side by side. Let the PLC itself record events with their time; OPC UA is too slow to see them.
With `'readwrite'` on an instance a client can write everything in it: inputs, outputs, inner variables, also of blocks from a compiled library (measured). An output that the program writes
is right again after the next call; an input that the program never passes keeps what the client wrote, for good: `Sim` of a library block, a mode, an interlock. Set such inputs in every call. Read each pin
once per call, calculate in `VAR_TEMP`, write the outputs at the end; no loop counter or pointer in `VAR`. An `ACTION` of a function block has **its own** `VAR_TEMP`: what it writes there does not come back to the body; use a function with a `VAR_IN_OUT`.
Give each number that a block remembers the range of its function, not a general limit, and test with values just outside of it: 1E11 is found by almost any check, 130 % is not.
Not the integral of a controller: after Man to Auto with a large error it is rightly far outside of 0 to 100, and any limit worked out from P and D of one call spoils a later one (seen: 80 % instead of 22 %). Keep it
three times, write all copies at the end of the call and compare them at the start of the next: the two that agree are right. Do not work it out again from the output: at a limit the output does not tell it
(seen in a model: 40 % off), and a derivative kick in the last output goes into the integral. On the way from Man to Auto start the derivative at 0 and set I = Out - P. Test such guards beside the plain law without any guard, on the same loop.
An output of a chart or an inner block that is read **before** that block is called carries what a client wrote into it: read it after the call. A button is cleared only when it was seen
(`t := OpStop; IF t THEN OpStop := FALSE; END_IF`): cleared in any case, a press between the reading and the clearing is lost, about 2 % in a full cycle.
OPC UA serves the flags of the steps of a chart too (`Step.x`, `Step._x`), and one write stops the chart for good or makes two steps active. Do not serve chart instances that no client needs; where
one is served, count the active steps (`_x`) before each call, and when it is not one, copy an instance that never ran over it, from a list without the attribute `symbol`.
That finds one write; two between the same two calls (the active step FALSE, another TRUE) move the chart and are not found. The flag that starts the integral of a controller again (Auto was on in the last call) needs the same
three copies as the integral.
Eight clients that connect in the same moment: one was lost; start them 0.5 s apart.
A connection can still be lost: exit code 3, repeat.
Lanes of different length: let each lane go through all test files by itself instead of waiting for the slowest after each file.
On a Mac a Time Machine backup can cut every connection at once ("No route to host"): `tmutil status` before a long run.
A test after a failed load judges the old program: let the load leave a mark (a checksum of the sources) and the tests ask for it.
The faults of a plant model belong in retained memory, or a restart test mends them by itself.

## Diagrams from text (PLCopenXML)

`app.import_xml(reporter, path)` with an `ImportReporter` that prints errors. Generated with `--target codesys`:

| Language | Generator | State |
|---|---|---|
| SFC | `sfc.py` | built, opened in the editor, ran as the chart says: alternative, parallel, entry, main, exit, qualifiers N S R P D L. Not run: SD, DS, SL; a branch in which every leg jumps |
| FBD, ladder | `netw.py` | 36 of 36 values right in simulation. The FBD editor does not show the titles; they are in the project. Not covered: EN / ENO, set and reset coils, edge contacts |
| CFC | none | not tried |

An action with qualifier `P` runs twice. What must happen once belongs in the step's `entry`.
An output that is set in `entry` alone keeps, until the next step, whatever a client writes over it. Set the outputs of a step in its `main` action too (tests: `examples/pumpstn`, B16).

## Build and messages

`app.generate_code()`, then `system.get_message_categories(True)` and `system.get_message_objects(category)`. Severity 1 and 2 are errors,
4 is a warning. Clear the categories before the build. `message.object` can throw when the object is gone.

A pointer that another block sets in its first pass is 0 before that: a block that uses it earlier in cycle 1 stops the PLC. Ask first whether the other one has run.

A program that no task calls may not be compiled at all: 0 errors prove nothing about it.

## Simulation

`device.set_simulation_mode(True)`, online application, login, start. No PLC is needed. One value takes about 0.2 s to read, so record fast
things in the PLC program.

## Soft PLC: first login, load

1. Start the service. **Without a licence it stops after 2 hours** (seen: 2 h 5 min after the start, `demo mode expired` in `PlcLog.csv`; the service ends, the
   program with it). Start it again; Windows may give up after 30 s (event 7009; seen twice, when the service had run for half an hour and for two hours; cause unknown): `cds.sh plc start` then starts it a second time. The demo is for trials: the vendor's licence terms decide what else it may be used for.
2. Where only scripts ran there is no gateway: `online.gateways.add_new_gateway('Gateway-1', {0: 'localhost', 1: 1217})`, once.
3. `device.set_gateway_and_ip_address(gateway, '127.0.0.1', 11740)`.
4. Once per PLC: `online.create_online_device(device).set_credentials_for_initial_user(user, password, True, False)`. User management stays on.
   The password needs capitals, digits and a special character; `connect()` is what complains, not this call.
5. `online.set_default_credentials(user, password)`, `online.create_online_application(app)`, `login(OnlineChangeOption.Never, True)`.
   This is a **full download**: it replaces what runs there. Then `start()`.
6. `create_boot_application()`: after a restart of the service the program ran again by itself.
7. Values: `read_value(name)`; `set_prepared_value(name, text)` and `write_prepared_values()`.

The password never stands in a script or on a command line: `cds.sh put-password` carries it on stdin into a file that only that machine can decrypt
(Windows DPAPI) and only SYSTEM and the Windows user can read, and the script reads that file. Spaces at its ends are cut off. `cds.sh first-user` is step 4.

**The engineering connection is not encrypted** in this setup. Use it only inside the machine that runs both CODESYS and the PLC, and keep its
port (11740) closed to the network.

## OPC UA

- Mark variables with `{attribute 'symbol' := 'readwrite'}` or `'read'`. Unmarked ones are not served; a write to a `'read'` one is refused.
- `app.create_symbol_config(True, True, Guid('0141eb75-141b-4ea1-9a8c-75f952b22a6c'))`: all three arguments are needed.
- Node id: `ns=4;s=|var|CODESYS Control Win V3 x64.Application.<list>.<variable>`.
- As installed the server refuses anonymous clients and offers no encryption. **By hand, once per PLC**, in the PLC shell: `cert-genselfsigned
  <number>` for the OPC UA server (`cert-getapplist` shows the number), then restart the service. After that it offers only encrypted endpoints.
- **By hand, once per client:** the first try puts its certificate into `.pki\quarantine`. Compare the fingerprint, move the file to
  `.pki\trusted\cert`, restart the service.
- **The server's certificate is pinned.** `opcua.py` sends the user and password only to a server with the stored certificate: read its fingerprint on the PLC (`cds.sh certs`),
  then `opcua.py <host> --pin <sha256>`. Tested with a false server at the same address: without the pin it was given a login, with it nothing was sent.
- One value: 3.7 ms median, 9.6 ms at most, over 200 reads. Subscriptions: not tried.
- **After a download no wait is needed**: clients that connected 0, 2, 5, 10 and 20 s after `cds.sh load` returned kept their connection (OPC UA
  and WebVisu each, five at a time). `load` returns with "state run".
- **A lost connection need not come from the PLC.** In 3 of 6 runs all connections broke, and it looked like the download. The Mac that ran the
  tests had closed them itself: its backup registered programs, macOS then set the rules of the installed VPNs again
  (`nesessionmanager`, "Re-setting policies because the installed apps changed") and closed open connections of Python and Chrome in the same
  moment. Neither PLC nor Windows had logged anything. `opcua.py` and `webvisu.py` end with exit code 3 then: nothing is judged, repeat the
  whole run. Runs during a backup of such a Mac are better put off.

## Modbus TCP and MQTT on the PLC

Measured on Control Win. Without a licence, one run with everything in one PLC: the MQTT client ends 2 h 0 min after the start of the service (its log line at the start says 30 minutes, which was not so), the Modbus TCP
server has no end of its own and runs until the runtime stops after 2 h 5 min. The program goes on without the MQTT client. A start of the service gives all of it back.
BACnet (the add-on CODESYS BACnet 2.0.0.0) answered for 2 h 1 min in that run: measured once. It has no login, so it was reachable from one test client only and was switched off again in the
configuration of the runtime after the test. There is no script for BACnet in this skill.

- **Modbus TCP server**: `device.add('Ethernet', id)`, below it "ModbusTCP Server Device", both ids from the device repository. It runs on plain sockets, without Npcap.
  Registers: `parameter.io_mapping.variable = 'Application.G.wCount'`. Holding registers go from the client to the PLC, input registers from the PLC to the client; a PLC
  variable mapped to a holding register is overwritten. Coil 0 is bit 8 of holding register 0 (bytes swapped). It listens on every address and has no login.
- **MQTT client**: library title "MQTT Client SL", but its **placeholder must be called `MQTT_Client_SL`**: under the title it is added and does not resolve (errors C77 for each block).
  Namespace `MQTT`: `MQTTClient`, `MQTTPublish`, `MQTTSubscribe`. Topics and passwords are WSTRING.
- Proven against Eclipse Mosquitto 2.1.4 with user and password: 12 messages in a row at 5 s, a command from outside, a wrong password (reported as error 16, the program goes on), broker stopped
  and started. **After an error the client block needs `xEnable` off and on again**; with 2 s off it was connected again in the same second. TLS was not tried.
