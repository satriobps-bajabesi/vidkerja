/* Renderer 7 karakter kartun 2D ekspresif dengan blink, lip-sync & tangan terikat */
(function () {
  function drawArm(ctx, sx, sy, ex, ey, color, handColor) {
    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 28;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.lineTo(ex, ey);
    ctx.stroke();

    ctx.strokeStyle = color;
    ctx.lineWidth = 18;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.lineTo(ex, ey);
    ctx.stroke();

    ctx.fillStyle = handColor;
    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.arc(ex, ey, 18, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }

  window.drawCharacter = function (ctx, cfg, state) {
    const p = window.PALETTE.speakers[cfg.id] || window.PALETTE.speakers.padil;
    const isSpeaking = state.speaker === cfg.id;
    const mouthOpen = isSpeaking ? Math.max(0.12, state.mouth_open || 0) : 0.0;
    const t = state.time_s;
    const bob = Math.sin(t * (isSpeaking ? 9.5 : 3.2) + cfg.x * 0.01) * (isSpeaking ? 6 : 3);
    const dir = cfg.facing === "left" ? -1 : 1;
    const blink = Math.sin(t * 2.1 + cfg.x) > 0.96;

    ctx.save();
    ctx.translate(cfg.x, cfg.y + bob);
    ctx.scale((cfg.scale || 1) * dir, cfg.scale || 1);

    ctx.fillStyle = "rgba(15, 23, 42, 0.25)";
    ctx.beginPath();
    ctx.ellipse(0, 128 - bob * 0.5, 92, 22, 0, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 34;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(-34, 24);
    ctx.lineTo(-40, 118);
    ctx.moveTo(34, 24);
    ctx.lineTo(42, 118);
    ctx.stroke();
    ctx.strokeStyle = p.pants;
    ctx.lineWidth = 22;
    ctx.beginPath();
    ctx.moveTo(-34, 24);
    ctx.lineTo(-40, 118);
    ctx.moveTo(34, 24);
    ctx.lineTo(42, 118);
    ctx.stroke();

    ctx.fillStyle = p.shirt;
    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 9;
    ctx.beginPath();
    ctx.roundRect(-72, -135, 144, 178, 38);
    ctx.fill();
    ctx.stroke();

    drawArm(ctx, -56, -98, -96, -26 + Math.sin(t * 3) * 6, p.shirt, p.skin);

    ctx.fillStyle = p.skin;
    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 9;
    ctx.beginPath();
    ctx.arc(0, -214, 78, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    if (cfg.id === "pak_rt" || cfg.id === "pak_rw") {
      ctx.fillStyle = cfg.id === "pak_rw" ? "#1e1b4b" : "#0f172a";
      ctx.beginPath();
      ctx.roundRect(-64, -304, 128, 48, 12);
      ctx.fill();
      ctx.stroke();
    } else if (cfg.id === "ibu_pkk") {
      ctx.fillStyle = p.accent;
      ctx.beginPath();
      ctx.arc(0, -216, 86, Math.PI * 0.92, Math.PI * 2.08);
      ctx.fill();
      ctx.stroke();
    } else if (cfg.id === "warga_kolam") {
      ctx.fillStyle = "#16a34a";
      ctx.beginPath();
      ctx.arc(0, -228, 84, Math.PI, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else {
      ctx.fillStyle = p.hair;
      ctx.beginPath();
      ctx.arc(0, -234, 76, Math.PI * 0.96, Math.PI * 2.04);
      ctx.fill();
      ctx.stroke();
    }

    const eyeY = -218;
    const isShock = cfg.mood === "shock" || cfg.mood === "panic";
    ctx.fillStyle = "#ffffff";
    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 5;
    if (blink) {
      ctx.beginPath();
      ctx.moveTo(-36, eyeY);
      ctx.lineTo(-10, eyeY);
      ctx.moveTo(14, eyeY);
      ctx.lineTo(40, eyeY);
      ctx.stroke();
    } else {
      const er = isShock ? 17 : 13;
      ctx.beginPath();
      ctx.arc(-22, eyeY, er, 0, Math.PI * 2);
      ctx.arc(26, eyeY, er, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#0f172a";
      ctx.beginPath();
      ctx.arc(-19, eyeY, isShock ? 6 : 7, 0, Math.PI * 2);
      ctx.arc(29, eyeY, isShock ? 6 : 7, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.strokeStyle = "#172033";
    ctx.fillStyle = "#991b1b";
    ctx.lineWidth = 6;
    if (mouthOpen > 0.08) {
      const mh = 10 + mouthOpen * 26;
      ctx.beginPath();
      ctx.ellipse(2, -172, 24, mh * 0.65, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else {
      ctx.beginPath();
      if (isShock) {
        ctx.arc(2, -170, 12, 0, Math.PI * 2);
      } else {
        ctx.moveTo(-18, -174);
        ctx.quadraticCurveTo(2, cfg.mood === "angry" ? -184 : -158, 22, -174);
      }
      ctx.stroke();
    }

    let hx = 102, hy = -34;
    if (cfg.pose === "fishing_strike" || cfg.pose === "fishing_hold" || cfg.pose === "fishing_cast") {
      hx = 108;
      hy = cfg.pose === "fishing_strike" ? -92 + Math.sin(t * 24) * 14 : -58;
      drawArm(ctx, 56, -98, hx, hy, p.shirt, p.skin);
      const rodMode = cfg.pose === "fishing_strike" ? "strike" : cfg.pose === "fishing_cast" ? "cast" : "hold";
      window.drawAttachedRod(ctx, hx, hy, rodMode, t);
    } else if (cfg.pose === "point" || cfg.pose === "thumbs_up" || cfg.pose === "peace" || cfg.pose === "cheer") {
      hx = 108;
      hy = -148 + Math.sin(t * 5) * 8;
      drawArm(ctx, 56, -98, hx, hy, p.shirt, p.skin);
    } else if (cfg.pose === "hand_over" || cfg.pose === "idle_carry") {
      hx = 112;
      hy = -48;
      drawArm(ctx, 56, -98, hx, hy, p.shirt, p.skin);
    } else {
      drawArm(ctx, 56, -98, hx, hy, p.shirt, p.skin);
    }

    ctx.restore();
  };
})();
