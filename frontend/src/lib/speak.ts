/** Read a phrase aloud with the browser's own voices (Web Speech synthesis): no network call, no key (DECISIONS #123). */
export function canSpeak(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && typeof window.SpeechSynthesisUtterance === "function";
}

export function speak(text: string, lang: string | null | undefined): void {
  if (!canSpeak()) return;
  const u = new window.SpeechSynthesisUtterance(text);
  u.lang = voiceLang(lang);
  u.rate = 0.85; // a little slower: the traveller is learning it
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}

/** The city's language tag as the browser's voices name it: zh-Hant → zh-TW, ja → ja-JP (others as they are). */
export function voiceLang(lang: string | null | undefined): string {
  const l = (lang || "zh-Hant").toLowerCase();
  if (l.startsWith("zh")) return l.includes("hans") || l.includes("cn") ? "zh-CN" : "zh-TW";
  if (l === "ja" || l.startsWith("ja-")) return "ja-JP";
  if (l === "ko" || l.startsWith("ko-")) return "ko-KR";
  return lang || "zh-TW";
}
