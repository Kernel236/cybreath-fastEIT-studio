# Problems and questions

**The browser says the connection is not private.**
CyBreath makes its own certificate, unknown to the browser. Choose *Advanced*, then *Proceed*: again with every new
certificate (a new network, when CyBreath is open to it). To never see the warning on a computer you trust, see
[The installation](../admin/installation.md#the-certificate).

**I closed the window with the setup code.**
Open CyBreath again: until the administrator exists, it shows the code again.

**"Docker is not installed", "Docker is not running", "This user may not use Docker yet".**
Install Docker, or start it (Docker Desktop on a Mac). On Linux, right after installing Docker, run once in a
terminal `sudo usermod -aG docker $USER`, then log out and in again.

**"CyBreath is running on this computer" while installing.**
Another CyBreath is running: stop it first. One runs at a time on a computer.

**"The folder of the backups is not there".**
Its disk is not connected. CyBreath starts without backups: connect the disk, then open CyBreath again.

**A recording stays "Processing".**
The worker analyses one recording at a time: the others wait. If one stays *Processing* for more than half an hour, it
can be processed again; if none moves, stop CyBreath and open it again.

**A colleague cannot open the address.**
CyBreath must be open to the network (*Also other computers*, see [The installation](../admin/installation.md)), and
the two computers on the same network. Some Wi-Fi networks keep devices apart: try a phone's hotspot. Use the address
the window of CyBreath gives (the IP changes from one network to the next).

**"Bad Request (400)".**
The address typed is not one of those CyBreath answers to. Use `https://localhost/` on its computer, or the address
its window gives.

**On Linux, a double click opens the file as text.**
Right-click it and choose *Run as a Program* (GNOME), or open a terminal in the folder of the app and type
`./"Install or open CyBreath.command"`.

**"CyBreath does not answer at https://localhost/ after 3 minutes".**
The services started but the app did not answer. In a terminal, in the folder of the app, `docker compose logs app`
shows why; often a first start that needed more time: open CyBreath again.

**The ports 80 or 443 are taken.**
Another program serves web pages on this computer (another web server, another CyBreath): stop it, then open CyBreath
again.

**A colleague gets "Bad Request (400)" with the IP.**
With a VPN on, or without a router, the IP CyBreath found may not be the one of your network: give the name instead,
`https://<name>.local/`.

**A colleague forgot the password.**
The administrator sets a new one in *Admin*, *Users*; the colleague then changes it with a click on their name, at the
top of the page. If the administrator forgot theirs: in a terminal, in the folder
of the app, `docker compose exec app python manage.py changepassword <name>`.
