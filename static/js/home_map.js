document.addEventListener('DOMContentLoaded', function () {
    var canvas = document.querySelector('.home-map-canvas');
    var svg = canvas && canvas.querySelector('.home-map-leaders');
    var lineLayer = svg && svg.querySelector('.home-map-leader-lines');
    var dotLayer = svg && svg.querySelector('.home-map-dot-layer');
    if (!svg || !lineLayer || !dotLayer) return;

    var namespace = 'http://www.w3.org/2000/svg';
    var dotElements = new Map();
    canvas.querySelectorAll('.home-map-spot.pin[data-has-dot="1"]').forEach(function (spot, index) {
        var bubbleX = Number(spot.dataset.bubbleX);
        var bubbleY = Number(spot.dataset.bubbleY);
        var dots = [];
        try {
            dots = JSON.parse(spot.dataset.dots || '[]');
        } catch (error) {
            dots = [];
        }

        spot.dataset.leaderIndex = String(index);
        var leaders = dots.map(function (point) {
            var dotX = Number(point.x);
            var dotY = Number(point.y);
            var dx = bubbleX - dotX;
            var dy = bubbleY - dotY;
            var distance = Math.hypot(dx, dy);
            var shorten = 7;
            var endX = bubbleX;
            var endY = bubbleY;
            if (distance > shorten) {
                endX = bubbleX - dx / distance * shorten;
                endY = bubbleY - dy / distance * shorten;
            }

            var line = document.createElementNS(namespace, 'line');
            line.setAttribute('x1', dotX);
            line.setAttribute('y1', dotY);
            line.setAttribute('x2', endX);
            line.setAttribute('y2', endY);
            line.setAttribute('marker-end', 'url(#home-map-arrow)');
            line.dataset.leaderIndex = String(index);
            lineLayer.appendChild(line);

            var dotKey = dotX.toFixed(3) + ',' + dotY.toFixed(3);
            var dot = dotElements.get(dotKey);
            if (!dot) {
                dot = document.createElementNS(namespace, 'circle');
                dot.setAttribute('cx', dotX);
                dot.setAttribute('cy', dotY);
                dot.setAttribute('r', '2.15');
                dot.setAttribute('class', 'home-map-dot');
                dotLayer.appendChild(dot);
                dotElements.set(dotKey, dot);
            }
            return { line: line, dot: dot };
        });

        function setActive(active) {
            leaders.forEach(function (leader) {
                leader.line.classList.toggle('is-active', active);
                leader.dot.classList.toggle('is-active', active);
            });
        }
        spot.addEventListener('mouseenter', function () { setActive(true); });
        spot.addEventListener('mouseleave', function () { setActive(false); });
        spot.addEventListener('focus', function () { setActive(true); });
        spot.addEventListener('blur', function () { setActive(false); });
    });
});
