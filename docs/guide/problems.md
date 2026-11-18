# Problems and questions

**The browser says the connection is not private.**
CyBreath makes its own certificate, unknown to the browser. Choose *Advanced*, then *Proceed*: once per computer and
browser. To never see the warning on a computer you trust, see [The installation](../admin/installation.md#the-certificate).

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

**A colleague forgot the password.**
The administrator sets a new one in *Admin*, *Users*. If the administrator forgot theirs: in a terminal, in the folder
of the app, `docker compose exec app python manage.py changepassword <name>`.
