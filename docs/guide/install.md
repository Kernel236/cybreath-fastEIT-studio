# Install

CyBreath runs on one computer, with Docker. You install it with a double click: windows of the system ask a few
questions, then the browser opens on the app. Nothing is installed on the computer outside the folder of the app,
except Docker, its images, the key of the backups and the entry *CyBreath* among your applications.

## What you need

- **Docker**:
  - on Linux, Docker Engine 28 or newer: [the guide of Docker](https://docs.docker.com/engine/install/) (on Ubuntu,
    "Install using the apt repository"). Then, once, in a terminal: `sudo usermod -aG docker $USER`, and log out and in
    again;
  - on a Mac, Docker Desktop: [the guide of Docker](https://docs.docker.com/desktop/setup/install/mac-install/).
    Docker Desktop is free for personal use, education and small organisations; a large organisation (more than 250
    employees or 10 million dollars of revenue) needs a subscription.
- **Disk**: about 2 GB for the app, plus the space of your recordings twice (the app and its backups).
- **A disk for the backups**, better another one (for example an external SSD): CyBreath makes its folder there.
- **Linux or macOS.** Windows is not supported yet.
- **Internet during the installation** (Docker builds the app on your computer). Afterwards CyBreath works without a
  network.

## Get the app

Download the folder of the app with `git clone` of its repository, where you like (for example in your home folder):
the updates will come with `git pull` (see [Update](update.md)). On a Mac, the first `git` asks to install the
developer tools of Apple: accept. Keep the folder: CyBreath runs from it.

## Run the installation

Double-click **`CyBreath.command`** in the folder of the app.

- On a **Mac** it opens in the Terminal. If macOS refuses to open a file downloaded from the internet, right-click it,
  choose *Open*, and confirm.
- On **Linux** it depends on the file manager: on KDE (Dolphin) choose *Execute*; on GNOME (Files) a double click
  opens it as text, so right-click it and choose *Run as a Program*. If no terminal window appears, open a terminal in
  the folder of the app and type `./CyBreath.command`: you will see what it is doing. After the
  installation CyBreath is among your applications, and opens its own terminal.

A terminal window stays open behind the questions: it shows what CyBreath is doing. Leave it open until the browser
opens.

The windows ask, one after the other:

1. **New installation, or Restore from backups.** Choose *New installation*. (To bring here the data of another
   installation, see [Backups and restore](backups.md#restore).)
2. **Who will open CyBreath.**
   - *Only this computer*: you work on it alone, at `https://localhost/`.
   - *Also other computers*: a demo, or a server for colleagues on the same network.

   You can change it later (see [The installation](../admin/installation.md)).
3. **Where the backups go**: choose the disk (or a folder on it). CyBreath makes its folder `CyBreath backups` there;
   an empty folder you chose is used as it is.

The key that opens the backups goes in your home folder, `cybreath-backup-key.txt`: never next to the backups, where
whoever found the disk would have both. The last window says where the backups and the key are.

Then Docker builds the app, which takes a few minutes the first time; a window says when CyBreath is ready.

## The first opening

The browser opens on the page *Create the administrator*.

1. **The warning of the browser** ("Your connection is not private", or similar). CyBreath makes its own certificate,
   which your browser does not know yet: choose *Advanced*, then *Proceed*. Again with every new certificate (see
   [The installation](../admin/installation.md#the-certificate)).
2. **The setup code.** The window of CyBreath shows a code like `94KG-VWV4-P9DD`. Type it in the page (small letters
   and spaces are fine). If you closed that window, open CyBreath again: it shows the code again, until the
   administrator exists.
3. **Your name and password.** You become the administrator: you will create the accounts of your colleagues and the
   studies (see [Accounts and studies](../admin/accounts.md)).

After that the page of the setup no longer exists, and the app opens on *Recordings*.

## Keep three copies of the key

The file `cybreath-backup-key.txt`, in your home folder, is the only thing that opens the backups. Keep three
copies, in three places:

- the file on the computer;
- your password manager (the key is one line of text, `AGE-SECRET-KEY-1...`);
- a printed sheet, at home.

Without the key the backups cannot be opened; whoever has it can open them.
