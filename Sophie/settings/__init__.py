__all__ = ["SophieSettings", "SophieSettingsService"]


def __getattr__(name: str):
    # Keep the public imports compatible while allowing credential hydration to
    # run before settings providers (and their environment snapshots) load.
    if name == "SophieSettings":
        from Sophie.settings.schemas import SophieSettings

        return SophieSettings
    if name == "SophieSettingsService":
        from Sophie.settings.service import SophieSettingsService

        return SophieSettingsService
    raise AttributeError(name)
