/* State machine deterministik: reset seluruh overlay per frame (anti flash-frame RT 08) */
(function () {
  const canvas = document.getElementById("sceneCanvas");
  const ctx = canvas.getContext("2d");

  const sceneBadge = document.getElementById("sceneBadge");
  const phoneInsert = document.getElementById("phoneInsert");
  const proposalInsert = document.getElementById("proposalInsert");
  const endingCard = document.getElementById("endingCard");
  const watermark = document.getElementById("watermark");

  function hideAllOverlays() {
    phoneInsert.classList.add("hidden");
    proposalInsert.classList.add("hidden");
    endingCard.classList.add("hidden");
    sceneBadge.classList.add("hidden");
  }

  function applyPhoneInsert(ins, progress) {
    document.getElementById("phoneApp").textContent = ins.app || "Chat";
    document.getElementById("phoneTitle").textContent = ins.title || "";
    const box = document.getElementById("phoneMessages");
    box.innerHTML = "";
    const msgs = ins.messages || [];
    const shown = Math.max(1, Math.min(msgs.length, Math.ceil(progress * (msgs.length + 0.6))));
    for (let i = 0; i < shown; i++) {
      const m = msgs[i];
      const div = document.createElement("div");
      div.className = "msg-bubble";
      div.textContent = m.text;
      const tm = document.createElement("div");
      tm.className = "msg-time";
      tm.textContent = m.time || "";
      div.appendChild(tm);
      box.appendChild(div);
    }
    phoneInsert.classList.remove("hidden");
  }

  function applyProposalInsert(ins) {
    document.getElementById("propOrg").textContent = ins.org || "";
    document.getElementById("propHeader").textContent = ins.header || "";
    document.getElementById("propHighlight").textContent = ins.highlight_label || "";
    const tbl = document.getElementById("propTable");
    tbl.innerHTML = "";
    (ins.items || []).forEach((row) => {
      const tr = document.createElement("tr");
      const td1 = document.createElement("td");
      td1.textContent = row[0];
      const td2 = document.createElement("td");
      td2.textContent = row[1];
      tr.appendChild(td1);
      tr.appendChild(td2);
      tbl.appendChild(tr);
    });
    document.getElementById("propStamp").textContent = ins.stamp || "ARSIP RT";
    proposalInsert.classList.remove("hidden");
  }

  function applyEndingCard(ins) {
    document.getElementById("endBadge").textContent = ins.badge || "ARSIP RT 08";
    document.getElementById("endTitle").textContent = ins.title || "";
    document.getElementById("endSub").textContent = ins.subtitle || "";
    document.getElementById("endCredit").textContent = ins.credit || "";
    endingCard.classList.remove("hidden");
  }

  window.renderFrame = function (state) {
    const sc = state.scene;
    const B = window.PALETTE.bleed;

    hideAllOverlays();
    watermark.textContent = state.watermark || "@bajabesi";

    const cam = sc.camera || {};
    const p = sc.progress || 0;
    const z0 = cam.zoom_start || 1.0;
    const z1 = cam.zoom_end || 1.0;
    const zoom = z0 + (z1 - z0) * p;
    const shakeAmp = Math.min(20, cam.shake || 0);
    const sx = shakeAmp ? Math.sin(state.frame * 1.9) * shakeAmp : 0;
    const sy = shakeAmp ? Math.cos(state.frame * 2.3) * shakeAmp : 0;
    const rawPanX = (cam.pan_x || 0) * p + sx;
    const rawPanY = (cam.pan_y || 0) * p + sy;
    const maxPan = B - 32;
    const panX = Math.max(-maxPan, Math.min(maxPan, rawPanX));
    const panY = Math.max(-maxPan, Math.min(maxPan, rawPanY));

    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, 1080, 1920);
    ctx.translate(540 + panX, 960 + panY);
    ctx.scale(zoom, zoom);
    ctx.translate(-540, -960);

    window.drawBackground(ctx, sc.background, state.time_s);
    window.drawSceneProps(ctx, sc.props, state.time_s, "back");
    (sc.characters || []).forEach((ch) => window.drawCharacter(ctx, ch, state));
    window.drawSceneProps(ctx, sc.props, state.time_s, "front");
    ctx.restore();

    const ins = sc.insert;
    if (ins && ins.type === "phone_notif") {
      applyPhoneInsert(ins, p);
    } else if (ins && ins.type === "proposal_doc") {
      applyProposalInsert(ins);
    } else if (state.is_ending_scene && ins && ins.type === "ending_card") {
      applyEndingCard(ins);
    } else {
      sceneBadge.textContent = sc.title || "";
      sceneBadge.classList.remove("hidden");
    }

    window.updateSubtitles(state);
  };

  window.renderFrame({
    frame: 0, time_s: 0, fps: 24, watermark: "@bajabesi",
    scene: {
      id: "scene_01_intro", index: 0, title: "Bojonggede Pagi Buta",
      background: "rumah_rt_pagi",
      camera: { zoom_start: 1, zoom_end: 1, pan_x: 0, pan_y: 0, shake: 0 },
      props: ["meja_teras", "kresek_proposal", "kresek_essen"],
      characters: [], insert: null, progress: 0
    },
    speaker: null, speaker_label: "", subtitle: "", mouth_open: 0, is_ending_scene: false
  });
})();
