# Backups and restore

## The backups

Once a day CyBreath saves the database and the recordings, encrypted, in the folder of the backups you chose (better
on another disk). It checks every hour whether a backup is due, so a laptop that is off at night still gets one.

```text
.cybreath-backups            the mark of the folder
files/recordings/*.bin.age   each recording, encrypted once (a recording never changes)
database/cybreath-*.tar.age  the database: all of the last 24 hours, then the last of each day, for 7 days
```

- **A backup now**: in a terminal, in the folder of the app, `deploy/backup.sh`. It answers, for example, "Backup
  done: the database (72 KB) and 1 new recording".
- **When the disk is not connected**, CyBreath starts without backups. Connect the disk, then open CyBreath again.
- **Eject the disk before unplugging it** (the system finishes writing first), as for any disk.
- **The administrator** reads the last backup at the bottom of *Recordings*, and a yellow band on every page when
  there has been no good backup for two days.

The backups are closed with a padlock that CyBreath keeps; only the key, which stays with you, opens them. Keep its
three copies (see [Install](install.md#keep-three-copies-of-the-key)).

## Restore

To bring the data of an installation to a new computer, or to start again on the same one:

1. On the new computer, or on the same one after stopping CyBreath and moving the folder `data` and the file `.env` of
   the old installation out of the folder of the app (on Linux `sudo mv`, because the database inside belongs to
   PostgreSQL), double-click `CyBreath.command` and choose **Restore from backups**.
2. Choose who opens CyBreath and the folder of the backups (or the disk that holds it), then *Restore it* for the last
   backup, or *Choose an earlier day*. The key is found by itself if `cybreath-backup-key.txt` is in your home folder;
   otherwise choose it. A summary says what that backup holds: confirm.
3. CyBreath puts back the database and the recordings, and checks that every recording is identical to the one
   uploaded, and every count the same as in the backup.
4. Log in with the accounts you had.

The new installation goes on with the same folder of backups and the same key. If the old installation still runs,
stop it: two installations making backups in the same folder would mix their archives.

A Mac does not read a disk formatted on Linux (ext4, Btrfs): it does not even show it, and if it offers to *Initialize*
the disk, choose *Ignore*, or it would be erased. To restore on a Mac, copy the folder of the backups to the Mac first
(with a USB stick or over the network; it is encrypted), with its hidden file `.cybreath-backups`, and choose that
copy.

A restore goes only into a new installation: an installation that already has a database is never overwritten. If a
restore stops because the backup is damaged, or a recording is missing from it, choose an earlier day.
