# Arquilab

Laboratorio local para ensayar una arquitectura antes de construirla. Armás el sistema con cajas y cables, le mandás tráfico y ves latencia, errores y el cuello de botella. La referencia de producto es el workbench de [SimuVeda](https://sysdesign.simuveda.in/workbench/): mismo gesto (diseñar, reproducir, romper), corrido entero en tu máquina.

Los números salen de un modelo de colas. No miden servidores reales.

## Arranque

```bash
docker compose up --build
```

Abrí [http://arquilab.home.lan](http://arquilab.home.lan). En la misma máquina también responde [http://127.0.0.1:11001](http://127.0.0.1:11001).

ES / EN cambia el idioma. El botón de modo claro u oscuro queda al lado y se recuerda en el navegador.

Los diseños que guardás quedan en un volumen de Docker (`arquilab_data`). No hace falta cuenta ni salida a internet para usarlo.

## Primera mirada

1. En Estudio abrí **Caché fría**. El tráfico arranca solo: mirá cómo se hunde Postgres y apretá **Aplicar el arreglo**. Cuando el error baja, el caso queda resuelto.
2. Subí los req/s hasta que alguna caja pase de verde a ámbar y después a rojo.
3. **Crear proyecto** abre un lienzo vacío. **Partir de una base** incluye Web con caché. **Guardar** lo deja en la lista, con el componente que se satura primero.
4. **Romper** hace una versión rápida de un incidente sobre el diseño que tengas abierto. **←** vuelve a la puerta.

Espacio manda o pausa el tráfico. Supr borra la caja o el cable seleccionado.

## Qué simula

| Caja | Qué hace con un request |
| --- | --- |
| Usuarios | Reparte el tráfico total de la barra |
| CDN / caché | Absorbe lecturas según el hit rate. La primera salida es el camino de miss |
| Balanceador | Manda cada request a una sola salida que siga viva |
| Gateway | El exceso del límite se rechaza rápido |
| Servicio, base, externo | Cola, capacidad por réplica y latencia media |
| Cola + worker | El cliente no espera. El backlog crece si los workers no alcanzan |

En un cable podés marcar lecturas o escrituras, reintentos y circuit breaker. Los reintentos suman carga en el instante siguiente: si el destino ya está caído, reintentar lo hunde más.

## Forma de un diseño

Exportar / importar usa JSON. También vale un archivo con `nodes`, `edges` y `workload`.
