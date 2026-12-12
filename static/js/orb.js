// A slowly rippling sphere of luminous latitude lines.
(() => {
    const canvas = document.querySelector('#orb');
    const ctx = canvas.getContext('2d');
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    const gradient = ctx.createLinearGradient(165, 140, 475, 380);
    gradient.addColorStop(0, '#76ffff');
    gradient.addColorStop(.42, '#459dff');
    gradient.addColorStop(.75, '#666aff');
    gradient.addColorStop(1, '#cd80ff');
    const glow = ctx.createRadialGradient(325, 260, 40, 325, 260, 270);
    glow.addColorStop(0, '#14419515');
    glow.addColorStop(.65, '#1f6ce942');
    glow.addColorStop(1, '#397cff00');
    function draw(t) {
        ctx.clearRect(0, 0, 650, 520);
        ctx.fillStyle = glow;
        ctx.fillRect(0, 0, 650, 520);
        ctx.fillStyle = gradient;
        ctx.globalCompositeOperation = 'lighter';
        for (let i = 0; i <= 90; i++) {
            const lat = (i / 90 - .5) * Math.PI;
            const radius = Math.cos(lat);
            const count = Math.round(196 * radius);
            ctx.beginPath();
            for (let j = 0; j < count; j++) {
                const a = j * Math.PI * 2 / count + t * .12;
                const wave = Math.sin(a * 3 + lat * 3 + t) * .2 + Math.cos(2 * a - t) * .11;
                const angle = lat + wave * radius;
                const r = 194 + 12 * Math.sin(4 * a + t + 5 * lat) * radius;
                const x = r * Math.cos(angle) * Math.cos(a);
                const z = Math.sin(a) * Math.cos(angle);
                const y = r * Math.sin(angle) * .97 + z * 42;
                const size = 1.85 + z * 1.26;
                ctx.rect(325 + x * .94 - y * .34, 260 + x * .34 + y * .94, size, size);
            }
            ctx.fill();
        }
        ctx.globalCompositeOperation = 'source-over';
    }
    let last = 0;
    function frame(ms) {
        if (!canvas.offsetWidth) return;
        if (ms - last > 50) {
            draw(ms / 1200);
            last = ms;
        }
        if (!motion.matches) requestAnimationFrame(frame);
    }
    if (canvas.offsetWidth) {
        draw(0);
        requestAnimationFrame(frame);
    }
})();
