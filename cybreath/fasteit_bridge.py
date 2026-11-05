"""The only module of the app that talks to fastEIT.

Every call to the library goes through here, so the rule "all the analysis is done by fastEIT" can be checked by
reading one file. For now it only reads the names fastEIT gives to the ventilator signals.
"""

from fasteit.preprocessing.pipeline import FLOW_CHANNEL, PRESSURE_CHANNELS, TIDAL_VOLUME_VALUE_CHANNELS, VOLUME_CHANNEL

# Where fastEIT finds the tidal volume of each breath, if no tidal volume is typed for the recording.
TIDAL_VOLUME_CHANNELS = (VOLUME_CHANNEL, FLOW_CHANNEL, *TIDAL_VOLUME_VALUE_CHANNELS)


def missing_inputs(recording):
    """What fastEIT will lack for this recording: the yellow "missing data" warning of the home.

    The same inputs that make fastEIT write a warning when it processes the recording:
    - no tidal volume (none typed, none in the file): no values in mL;
    - no heart rate: the cardiac component is not filtered;
    - no airway pressure: no PEEP, plateau, driving pressure or automatic PEEP steps.

    Returns:
        The missing inputs, e.g. ["heart rate"]; empty if nothing is missing or the file cannot be analysed.
    """
    if not recording.analysable:
        return []
    signals = set(recording.signals)
    missing = []
    if recording.tidal_volume_ml is None and not signals.intersection(TIDAL_VOLUME_CHANNELS):
        missing.append("tidal volume")
    if recording.heart_rate_bpm is None:
        missing.append("heart rate")
    if not signals.intersection(PRESSURE_CHANNELS):
        missing.append("airway pressure")
    return missing
