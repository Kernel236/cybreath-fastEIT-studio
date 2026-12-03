# Every day

## Open and stop

Open **CyBreath** among your applications (the menu on Linux, Applications or the Dock on the Mac), or double-click
`Install or open CyBreath.command` in the folder of the app.

- **When it is stopped**, it starts it (a few seconds) and opens the browser.
- **When it is running**, it asks whether to stop it. *Leave it running* opens the browser.

Stopping CyBreath stops nothing else, and never touches the data: they stay in the folder of the data until the next
start. When Docker starts with the computer, CyBreath comes back by itself after a restart, but with the addresses of
before (a new network needs new ones) and without the backups if their disk was not connected yet: open CyBreath once
after a restart, and it sets both right.

## Your password

A click on your name, at the top of every page, changes your password: the old one, then the new one twice. A forgotten
password is set again by the administrator (see [Accounts and studies](../admin/accounts.md)).

## The address

- On the computer where CyBreath runs: `https://localhost/`.
- From the other computers of the same network, when CyBreath is open to them: the window of CyBreath gives the
  address, with the IP of the moment (`https://192.168.1.16/`) or with the name of the computer
  (`https://<name>.local/`). The IP can change from one network to the next: open CyBreath again and it gives the new
  one.

Each person logs in with an account made by the administrator.

## One at a time

One CyBreath runs on a computer at a time: they would share the same addresses.

## A recording in progress

When you stop CyBreath while it is processing a recording, that analysis stops too. The recording stays *Processing*
for half an hour, then it can be processed again (see [Analyse a study](analyse.md#4-process)).
