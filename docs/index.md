<!-- markdownlint-disable-next-line MD041 - the banner, with the name, comes first on purpose -->
![CyBreath - fastEIT Studio](assets/banner.svg)

# CyBreath - fastEIT Studio

A web app for the Electrical Impedance Tomography (EIT) recordings of a clinical study: from the files of the device
to tables ready for statistical analysis. All the analysis is done by the
[fastEIT](https://kernel236.github.io/fastEIT/0.7/) library; CyBreath collects your choices and shows its results.

![Review the breaths of a PEEP trial](assets/screens/review-peep-trial.webp)

## A study, in five steps

1. **Upload** the recordings of a study (Dräger `.bin`, Timpel exports).
2. **Segment** each one: its tidal phases, its PEEP trials, the parts to leave out.
3. **Process**: fastEIT finds every breath, checks it, and computes the indices.
4. **Review** the breaths and the results, correct what needs it, and **approve**.
5. **Export** the approved recordings: three tables, with one row per recording and phase, per breath used, and per
   PEEP step.

## Where to start

- **I want to install it and use it**: [Install](guide/install.md), then [Analyse a study](guide/analyse.md).
- **I administer it**: [Accounts and studies](admin/accounts.md) and [The installation](admin/installation.md).
- **I review how it works**: [Architecture](how/architecture.md), [The Django app](how/django-app.md), and the
  [Reference](reference/index.md) generated from the code.

CyBreath runs on one computer, with Docker; you open it in the browser, on that computer only or also from the other
computers of the same network. The recordings and the database stay on that computer; the backups go, encrypted, to a
folder of your choice.

*Research use only - not a medical device.*
