/* Pengelola Subtitle & Speaker Tag (menggunakan display_text asli non-fonetik) */
(function () {
  window.updateSubtitles = function (state) {
    const wrap = document.getElementById("subtitleWrap");
    const tag = document.getElementById("speakerTag");
    const txt = document.getElementById("subtitleText");

    if (!state.subtitle) {
      wrap.classList.add("hidden");
      return;
    }

    wrap.classList.remove("hidden");
    const prof = (window.PALETTE.speakers && window.PALETTE.speakers[state.speaker]) || {
      label: (state.speaker_label || "NARATOR").toUpperCase(),
      badgeBg: "#fbbf24"
    };
    tag.textContent = (state.speaker_label || prof.label).toUpperCase();
    tag.style.background = prof.badgeBg || "#fbbf24";
    txt.textContent = state.subtitle;
  };
})();
