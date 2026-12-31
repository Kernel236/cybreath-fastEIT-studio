# Security and privacy

*Research use only - not a medical device.* CyBreath analyses recordings for research; no function suggests a
clinical decision.

## Where the data are

- **The recordings and the database** stay on the computer of the installation, in the folder of the data. Each file
  is saved with a generated name; its original name stays only in the database.
- **The backups** go, encrypted, to the folder of the backups. Only the key, kept by the administrator, opens them.
- **Nothing leaves the computer**: no service on the internet, no tracking, no font or script from the internet in
  the pages.
- **The exports** carry the codes of the patients, never names of people.

## Who reaches the app

- Only through HTTPS; with *only this computer*, nobody from the network at all.
- Every page needs a login, except the landing page and the login itself. Each person sees only the recordings of
  their studies (see [Accounts and studies](accounts.md)).
- A login lasts 12 hours without using the app.
- The files of the recordings are never served to the browser: only the pages of the app read them, after checking who
  is asking.
- The page that creates the first administrator needs a code shown only on the computer of the installation, and
  disappears once the administrator exists.

## The backups

The installation keeps only the padlock of the backups (the public key of [age](https://age-encryption.org)): it can
close a backup, never open one, so a disk of backups found by someone cannot be opened without the key.

The computer is another matter: its folder of the data is not encrypted, and the first copy of the key is a file on
it. Encrypt the disk of the computer (FileVault on the Mac, LUKS on Linux), and keep the other copies of the key
elsewhere. The folder of the backups holds only a
fingerprint of the padlock, never the padlock itself: whoever finds the disk cannot slip a false backup in.

A risk accepted: someone who knows the padlock (it is in the `.env` of the computer, which holds the data anyway) and
can write on the disk of the backups could prepare a false backup; a restore runs it in the database of a new
installation. Keep the disk of the backups as you keep the computer.

## What is not in the repository

No file of a patient, ever: not in the folder of the app's media, not in the tests, not in a commit. The tests and the
documentation use synthetic recordings, public anonymous ones, and, for the pictures of a PEEP trial, one recording
without any name, code or date.
