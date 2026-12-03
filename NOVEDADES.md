## Clipeador v1.2.0

### ⚡ Aceleración con GPU NVIDIA
- Nuevo botón **⚡ Activar GPU** en el panel de la izquierda (aparece si tienes tarjeta NVIDIA).
- Descarga una sola vez las librerías oficiales de NVIDIA (cuBLAS 12 y cuDNN 9, ~1.3 GB) y verifica que lleguen completas.
- Compatible con la serie **RTX 50** (5070, 5080, 5090) y anteriores.
- La transcripción pasa de decenas de minutos a pocos minutos.
- Casilla **Usar GPU** para apagarla si la necesitas para otra cosa (por ejemplo, mientras juegas).

### 🧠 Nuevo modelo: large-v3-turbo
- Casi la precisión de `large-v3`, mucho más rápido. Recomendado si activaste la GPU.

### 🔧 Mejoras
- Si la GPU falla, el registro ahora muestra el motivo exacto y continúa con CPU.
- Aviso si tu driver de NVIDIA es demasiado viejo (se necesita 570 o más nuevo).
