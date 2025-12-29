// Configura el aforo máximo leyendo el valor del HTML
const maxCapacityElem = document.getElementById('max-capacity');
const maxCapacity = parseInt(maxCapacityElem.textContent);

const peopleCountElem = document.getElementById('people-count');
const percentageElem = document.getElementById('percentage');
const progressBarElem = document.getElementById('progress-bar');
const heatmapToggle = document.getElementById('heatmap-toggle');
const videoCanvas = document.getElementById('video-canvas');
const ctx = videoCanvas.getContext('2d');

// Configurar tamaño inicial del canvas
videoCanvas.width = 640;
videoCanvas.height = 480;

// Conectar con Socket.IO
const socket = io();

// Escuchar actualizaciones del conteo de personas
socket.on('person_count_update', function(data) {
    const count = data.count;
    peopleCountElem.textContent = count;
    
    // Calcular y actualizar el porcentaje
    const percentage = (count / maxCapacity) * 100;
    percentageElem.textContent = `${Math.round(percentage)}%`;
    progressBarElem.style.width = `${percentage}%`;
    
    // Cambiar el color de la barra según el porcentaje
    if (percentage > 80) {
        progressBarElem.className = 'progress-bar bg-danger';
    } else if (percentage > 50) {
        progressBarElem.className = 'progress-bar bg-warning';
    } else {
        progressBarElem.className = 'progress-bar bg-success';
    }
});

// Escuchar frames del video desde el backend
socket.on('video_frame', function(data) {
    const img = new Image();
    img.onload = function() {
        if (!ctx) {
            console.error('Contexto 2D del canvas no disponible!');
            return;
        }

        if (isFirstFrame) {
            console.log('Primer frame recibido. Imagen size:', img.width, 'x', img.height, '; Canvas size:', videoCanvas.width, 'x', videoCanvas.height);
            videoCanvas.width = img.width;
            videoCanvas.height = img.height;
            isFirstFrame = false;
        }
      
        // Dibujar la imagen en el canvas
        ctx.drawImage(img, 0, 0, videoCanvas.width, videoCanvas.height);
        
        // Si hay datos de posiciones, dibujar los IDs
        if (data.positions) {
            ctx.font = '14px Arial';
            ctx.fillStyle = 'white';
            ctx.strokeStyle = 'black';
            ctx.lineWidth = 3;
            
            data.positions.forEach(pos => {
                const x = pos.x * videoCanvas.width / 100;
                const y = pos.y * videoCanvas.height / 100;
                const text = `ID: ${pos.id}`;
                
                // Dibujar texto con borde para mejor visibilidad
                ctx.strokeText(text, x, y);
                ctx.fillText(text, x, y);
            });
        }
    };
    img.onerror = function() {
        console.error('Error cargando imagen Base64');
    };
    img.src = 'data:image/jpeg;base64,' + data.image;
});

// Manejar el toggle del mapa de calor
heatmapToggle.addEventListener('change', async function() {
    try {
        const response = await fetch("{{ url_for('main.toggle_heatmap_route') }}", {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        if (data.error) {
            console.error('Error del servidor:', data.error);
            this.checked = !this.checked; // Revertir el toggle
            return;
        }
    } catch (error) {
        console.error('Error al cambiar el mapa de calor:', error);
        this.checked = !this.checked; // Revertir el toggle
    }
});

// **NO hacer recarga continua del video**
// El stream MJPEG lo hace el navegador automáticamente
// Elimina cualquier setInterval o función que recargue la imagen
