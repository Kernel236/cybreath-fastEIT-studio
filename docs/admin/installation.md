# The installation

The installation writes its choices in the file **`.env`**, in the folder of the app. Each setting is explained in
`.env.example`. To change one: change the `.env`, then open CyBreath again (if it is running, stop it first).

The `.env` holds the secrets of the installation: never in git, never sent to anybody.

| Setting | What it is |
| --- | --- |
| `CYBREATH_LISTEN` | who opens CyBreath: `127.0.0.1` only this computer, `0.0.0.0` also the network |
| `CYBREATH_DATA` | the folder of the database and of the recordings |
| `CYBREATH_BACKUPS` | the folder of the backups |
| `CYBREATH_HOSTS` | the addresses of this computer: written at every start, do not change it |
| `CYBREATH_SECRET_KEY`, `POSTGRES_PASSWORD` | secrets made by the installation: changing the first logs everybody out |
| `CYBREATH_BACKUP_RECIPIENT` | the padlock of the backups (a public key): it closes them, it cannot open them |

## Only this computer, or the network

With `127.0.0.1` the ports of CyBreath are closed to the network: nobody else reaches it, whatever the firewall says
(Docker opens its ports by itself, past the firewall of the system). With `0.0.0.0` the computers of the same network
reach it at the address its window gives.

## Moving the data

Stop CyBreath, move the folder of `CYBREATH_DATA` (on Linux, its subfolder `postgres` belongs to the database:
`sudo mv`), write its new place in the `.env`, and open CyBreath again. By default the data are in the folder of the
app (`data/`), simple for one computer; once moved, keep them outside the folder of the app, where an update never
reaches them. The folder carries a mark, `.cybreath`: when it is not there (a disk not connected) CyBreath does not
start, rather than start empty.

## The certificate

HTTPS needs a certificate. The installation makes a small certificate authority of its own (in the folder of the data,
`ca/`, made once and always reused) and a certificate for the addresses of the moment: a new one when the addresses
change (CyBreath open to the network, on another network), and every two years. Browsers do not know this authority,
hence their warning, again with every new certificate.

To remove the warning on a computer you trust, add the file `ca/rootCA.pem` of the folder of the data to the trusted
authorities of its browser. Only on computers you trust: whoever had the private key of the authority (`ca/rootCA-key.pem`,
which never leaves the folder of the data) could impersonate this server.

On a server of a hospital, its IT gives a certificate of the hospital's authority, which the browsers there already
trust: this setup is prepared with the IT.
