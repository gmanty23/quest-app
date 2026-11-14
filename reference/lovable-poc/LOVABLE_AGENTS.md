<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.
<!-- LOVABLE:END -->

- Keep tab navigation state-driven within the index route; quest lifecycle state belongs in the parent so accepted missions survive tab switches.
- Keep quest transition rules in a browser-safe pure module with focused tests; activeQuests and quest-ID-keyed progress belong to the parent, and all mission-specific actions require an ID so local simulations cannot mutate another mission.
- Normalize legacy single-mission state at both rendering and reducer boundaries so live preview updates preserve existing missions and progress without requiring a reload.
- Implement the quest experience in its own component using the shared Button and semantic theme tokens to preserve the existing visual system.
- Keep the simulated map presentation separate from quest lifecycle rules; combine discovery and active quests using stable quest-ID coordinates, prioritize active status for duplicate IDs, and use discovery actions only for unaccepted pins while active previews navigate to mission details.
- Keep completed journal entries in index-level React state and append reflections before removing only the completed quest; browser-safe Passport helpers preserve cross-tab memories without persistence, while a dedicated Passport view uses shared controls and an accessible phone-width dialog.
- Pinning is a flag on completed missions toggled from the journal dialog; the Trip DNA showcase derives its row from the same pinned entries via shared helpers, and the Stamp component is reused at a smaller size there.
- Keep Field Notes data in a browser-safe module and its simulated question state in a quest-keyed, accessible dialog component; generated notes stay isolated from mission lifecycle state and reset for a new mission.
- Keep quest cards text-first and spoiler-free: no photos and no placeholder panel above the text, so the mission title is the top-most element of an evenly padded card; quest image data stays untouched for other screens.
- Keep expanded quest lore in the browser-safe quest-stories module keyed by quest ID (and subquest text), rendered as a collapsed Story & Context accordion inside CardShell so both Discovery, Active and map previews stay consistent.
- Keep presentation DNA defaults and simulated voice output in a browser-safe data module so their inferred interests can be tested independently of the profile UI.
- Keep supplied badge artwork separate from journal memory photos on completed entries; shared Stamp renders artwork with an icon fallback for future completions.
- Keep presentation journal fixtures under demo/past IDs separate from live quest IDs so completing a demonstration mission still appends its reflection.
- Store solved graffiti trivia in quest-keyed checklist progress; notify on its all-objectives-complete transition without removing the active mission or auto-saving a journal entry.
