from dataclasses import dataclass

from . import steam_pb2 as pb


@dataclass(frozen=True, slots=True)
class GameMetadata:
    app_id: int
    name: str | None


@dataclass(frozen=True, slots=True)
class AchievementProgress:
    app_id: int
    unlocked: int | None
    total: int | None
    cache_time: int | None


async def get_game_metadata(client, app_id):
    response = await client.unified.request(
        "Player.GetOwnedGames#1",
        pb.CPlayer_GetOwnedGames_Request(
            steamid=client.steam_id,
            include_appinfo=True,
            include_played_free_games=True,
            appids_filter=[app_id],
            include_free_sub=True,
            skip_unvetted_apps=False,
            language="english",
        ),
        pb.CPlayer_GetOwnedGames_Response,
    )

    for game in response.games:
        if game.appid == app_id:
            return GameMetadata(
                app_id=app_id,
                name=game.name or None,
            )

    return GameMetadata(app_id=app_id, name=None)


async def get_achievement_progress(client, app_id):
    response = await client.unified.request(
        "Player.GetAchievementsProgress#1",
        pb.CPlayer_GetAchievementsProgress_Request(
            steamid=client.steam_id,
            language="english",
            appids=[app_id],
        ),
        pb.CPlayer_GetAchievementsProgress_Response,
    )

    for progress in response.achievement_progress:
        if progress.appid == app_id:
            return AchievementProgress(
                app_id=app_id,
                unlocked=(
                    progress.unlocked
                    if progress.HasField("unlocked")
                    else None
                ),
                total=(
                    progress.total
                    if progress.HasField("total")
                    else None
                ),
                cache_time=(
                    progress.cache_time
                    if progress.HasField("cache_time")
                    else None
                ),
            )

    return AchievementProgress(
        app_id=app_id,
        unlocked=None,
        total=None,
        cache_time=None,
    )
