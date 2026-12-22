"""What the site tracks, how it is grouped into categories, and which source decides each field."""

ARENA = "Arena"
AA = "Artificial Analysis"
AA_API = "https://artificialanalysis.ai/api/v2"

# arena:  subset of the lmarena-ai/leaderboard-dataset that decides the field
# rule:   how the subset is turned into a ranking (see update.py)
# aa:     Artificial Analysis endpoint. It is the second opinion when `arena` is
#         set, and the deciding source when it is not.
# how:    one sentence on what the ranking measures, shown to readers
FIELDS = [
    dict(key="overall", tab="Overall", arena="text_style_control", rule="rating", aa="language", aa_rule="intelligence",
         how="People see two anonymous answers to the same question and vote for the better one."),
    dict(key="images", tab="Making images", arena="text_to_image", rule="rating", aa="media/text-to-image", aa_rule="elo",
         how="People compare two images made from the same description."),
    dict(key="image-editing", tab="Editing images", arena="image_edit", rule="rating", aa="media/image-editing", aa_rule="elo",
         how="People compare two edits of the same image."),
    dict(key="video", tab="From text", arena="text_to_video", rule="rating", aa="media/text-to-video", aa_rule="elo",
         how="People compare two videos made from the same description."),
    dict(key="image-to-video", tab="From an image", arena="image_to_video", rule="rating", aa="media/image-to-video", aa_rule="elo",
         how="People compare two videos made from the same still image."),
    dict(key="video-editing", tab="Editing video", arena="video_edit", rule="rating",
         how="People compare two edits of the same video."),
    dict(key="coding", tab="Coding", arena="webdev", rule="rating",
         how="People ask for a website or app, try two anonymous results and vote for the better one."),
    dict(key="agents", tab="Agents", arena="agent_capability", rule="index",
         how="Agents work through many steps with tools. Scores come from real user sessions."),
    dict(key="search", tab="Web search", arena="search_style_control", rule="rating",
         how="People compare two anonymous answers that had to look things up online."),
    dict(key="voice", tab="Text to speech", aa="media/text-to-speech", aa_rule="elo",
         how="People compare two voices reading the same text."),
    dict(key="transcription", tab="Transcription", aa="media/speech-to-text", aa_rule="wer",
         how="Share of words each model gets wrong. Lower is better."),
    dict(key="songs", tab="Songs with vocals", aa="media/music/with-vocals", aa_rule="elo",
         how="People compare two songs made from the same description."),
    dict(key="instrumentals", tab="Instrumental", aa="media/music/instrumental", aa_rule="elo",
         how="People compare two instrumental tracks made from the same description."),
    dict(key="value", tab="Value", arena="agent_capability", rule="value", aa="language", aa_rule="value",
         how="The cheapest model per task among the ten strongest for agent work."),
    dict(key="open", tab="Open", arena="text_style_control", rule="open",
         how="The highest-placed model that anyone can download, using the same votes as best overall."),
    dict(key="speed", tab="Speed", aa="language", aa_rule="speed",
         how="The fastest writer among the twenty models Artificial Analysis scores highest."),
]
BY_KEY = {f["key"]: f for f in FIELDS}

# (drawing, title, short name, fields). The first field that has data names the winner on the home page.
CATEGORIES = [
    ("overall", "Best overall", "Overall", ["overall"]),
    ("image", "Best image", "Image", ["images", "image-editing"]),
    ("video", "Best video", "Video", ["video", "image-to-video", "video-editing"]),
    ("coding", "Best for coding", "Coding", ["coding"]),
    ("agents", "Best for agents", "Agents", ["agents"]),
    ("search", "Best for web search", "Web search", ["search"]),
    ("voice", "Best voice", "Voice", ["voice", "transcription"]),
    ("music", "Best music", "Music", ["songs", "instrumentals"]),
    ("value", "Best value", "Value", ["value"]),
    ("open", "Best open model", "Open", ["open"]),
    ("speed", "Fastest", "Fastest", ["speed"]),
]

ORG_NAMES = {
    "openai": "OpenAI", "anthropic": "Anthropic", "google": "Google", "meta": "Meta", "xai": "xAI", "bytedance": "ByteDance",
    "alibaba": "Alibaba", "moonshot": "Moonshot", "deepseek": "DeepSeek", "minimax": "MiniMax", "microsoft": "Microsoft",
    "zai": "Z.ai", "tencent": "Tencent", "kling": "Kling", "mistral": "Mistral", "xiaomi": "Xiaomi", "nvidia": "Nvidia",
    "bfl": "Black Forest Labs", "ibm": "IBM", "amazon": "Amazon", "stepfun": "StepFun", "cohere": "Cohere",
    "thinkingmachines": "Thinking Machines", "elevenlabs": "ElevenLabs", "runway": "Runway", "luma": "Luma",
}
ORG_ALIAS = {
    "microsoftai": "microsoft", "microsoftazure": "microsoft", "zhipu": "zai", "zhipuai": "zai",
    "moonshotai": "moonshot", "kimi": "moonshot", "spacexai": "xai", "bytedanceseed": "bytedance",
    "alibabacloud": "alibaba", "qwen": "alibaba", "klingai": "kling", "kuaishou": "kling",
    "mistralai": "mistral", "googledeepmind": "google", "metaai": "meta", "blackforestlabs": "bfl", "thinky": "thinkingmachines", "lumaai": "luma", "runwayml": "runway",
}
