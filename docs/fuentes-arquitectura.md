# Fuentes de arquitecturas en producción

Lectura hecha el 17 de diciembre de 2026. Cada número de este archivo está en la página que se cita. Si la página no da el número, acá no aparece.

La prioridad de búsqueda fue Meta, Amazon, Apple, Netflix y Google. Después, los centros de arquitectura de AWS, Google Cloud y Azure, y las fichas de los componentes que el laboratorio ya tiene mapeados para exportar.

Las matrices largas de tipos de máquina y de regiones no se copian enteras. Cambian por región y por fecha. Acá queda la característica que define al componente y el enlace a la tabla oficial leída ese día.

## Sitios de primera mano

| Sitio | Qué publica | Dirección |
| --- | --- | --- |
| Engineering at Meta | Sistemas que corren en producción en Meta, escritos por el equipo | https://engineering.fb.com/ |
| USENIX / papers de Meta | La versión citable de TAO | https://www.usenix.org/ |
| Amazon Science y All Things Distributed | Papers de los sistemas de Amazon.com, entre ellos Dynamo | https://www.amazon.science/ y https://www.allthingsdistributed.com/ |
| Amazon Builders' Library | Cómo diseñan, sueltan y operan los sistemas de Amazon | https://builder.aws.com/learn/topics/builders-library |
| AWS Well-Architected | La forma estándar de AWS para fiabilidad, rendimiento y costo | https://docs.aws.amazon.com/wellarchitected/latest/framework/reliability.html |
| Netflix Tech Blog | El borde, la caché y el reparto de video, escritos por Netflix | https://netflixtechblog.com/ |
| Open Connect | La red de entrega de Netflix, documento del propio programa | https://openconnect.netflix.com/Open-Connect-Overview.pdf |
| Google SRE | Cómo opera Google la producción. El libro es público | https://sre.google/sre-book/table-of-contents/ |
| Google Research | Papers de Borg, Bigtable, Spanner, Maglev | https://research.google/ |
| Google Cloud Architecture Center | La forma estándar de Google Cloud | https://docs.cloud.google.com/architecture/framework |
| Apple Machine Learning Research | Lo que Apple publica de sus sistemas de entrenamiento | https://machinelearning.apple.com/ |
| Azure Architecture Center | Patrones de diseño y fiabilidad, agnósticos de producto | https://learn.microsoft.com/en-us/azure/architecture/patterns/ |
| Azure Well-Architected | Qué patrón sostiene la fiabilidad | https://learn.microsoft.com/en-us/azure/well-architected/reliability/design-patterns |
| Documentación de AWS, Google Cloud y Microsoft Learn | Características y cuotas de cada componente | En cada ficha de más abajo |

Quedaron afuera los resúmenes de terceros sobre Apple (blogs de herramientas, portafolios personales). No son la fuente.

## Casos reales

### Meta

El grafo social no se puede partir en pedazos independientes y se lee mucho más de lo que se escribe. Una vista se arma en el momento, en unos cientos de milisegundos, y algunos objetos (una foto de una celebridad) se disparan. Meta lo resolvió con una caché enorme delante de MySQL, y después con un almacén de grafos que esconde esa complejidad.

| Sistema | Qué problema cierra | Cómo | Fuente |
| --- | --- | --- | --- |
| Memcache | MySQL no rinde con el patrón de lectura del grafo. El buffer de InnoDB asume localidad espacial; el grafo tiene localidad por tiempo de creación, y muchas lecturas preguntan por una relación que no existe | Caché de clave-valor al costado de MySQL. En 2005 ya estaba en los web servers. El producto tiene que llenar la caché en un miss y mantener la consistencia: memcache no lo hace solo | [Scaling memcache at Facebook](https://engineering.fb.com/2013/04/15/core-infra/scaling-memcache-at-facebook/), 15 de abril de 2013. El grafo tenía más de un billón de objetos y conexiones |
| mcrouter | Hace falta enrutar el protocolo memcached entre miles de servidores y decenas de clusters | Router de protocolo. En el pico manejaba cerca de 5 mil millones de pedidos por segundo. Instagram lo usó en AWS antes de pasar a la infraestructura de Facebook | [Introducing mcrouter](https://engineering.fb.com/2014/09/15/web/introducing-mcrouter-a-memcached-protocol-router-for-scaling-memcached-deployments/), 15 de septiembre de 2014 |
| TAO | El ingeniero de producto escribía contra dos modelos (SQL y clave-valor) y se equivocaba de consistencia y de esquema | API de objetos y asociaciones. Caché en dos niveles: un líder y varios seguidores, para poder agregar servidores sin agrandar un solo nivel. El líder serializa las escrituras y manda invalidaciones a los seguidores. El seguidor que originó la escritura se actualiza de forma síncrona. Abajo sigue MySQL | [TAO: The power of the graph](https://engineering.fb.com/2013/06/25/core-infra/tao-the-power-of-the-graph/), 25 de junio de 2013. Paper: [ATC 2013](https://files.usenix.org/s3fs-public/cdn/atc13-bronson.pdf) |
| Consistencia de la caché | Una caché de ese tamaño se desfasa | Por una medida interna, la consistencia de TAO pasó de 99,9999 % (seis nueves) a 99,99999999 % (diez nueves) | [Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/), 8 de junio de 2022 |

### Amazon

Amazon.com publica el sistema y, por separado, las reglas con las que lo opera. El paper es de 2007. La biblioteca de constructores es el manual vigente de la misma casa.

| Sistema o práctica | Qué problema cierra | Cómo | Fuente |
| --- | --- | --- | --- |
| Dynamo | El carrito, la sesión, las preferencias y el catálogo no necesitan un esquema relacional, y una caída chica cuesta ventas | Clave-valor de alta disponibilidad. Parte y replica con hashing consistente. En una falla afloja la consistencia y deja que la aplicación resuelva el conflicto con versiones. Sin administrador central: un nodo entra o sale sin repartir a mano | [Amazon Science](https://www.amazon.science/publications/dynamo-amazons-highly-available-key-value-store) y el [PDF del paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf), SOSP 2007. La plataforma corría sobre decenas de miles de servidores. El carrito atendió decenas de millones de pedidos y más de 3 millones de checkouts en un día. La sesión, cientos de miles de sesiones concurrentes |
| Timeouts, reintentos y jitter | Un fallo chico, reintentado por todos a la vez, tira el servicio que todavía estaba vivo | Timeout para no esperar para siempre. Reintento con espera exponencial y jitter para no sincronizar a los clientes. La API tiene que ser idempotente para que el reintento no duplique el efecto | [Timeouts, retries, and backoff with jitter](https://builder.aws.com/learn/topics/builders-library) y el resumen en el [blog de arquitectura de AWS](https://aws.amazon.com/blogs/architecture/reinvent-2019-introducing-the-amazon-builders-library-part-i/), diciembre de 2019 |
| Load shedding | Llega más trabajo del que se puede terminar | Se rechaza el exceso temprano y se sigue atendiendo lo que entra | David Yanacek, Builders' Library, misma colección |
| Cola que no se drena | Un backlog puede crecer más rápido de lo que el consumidor puede vaciar, y a partir de ahí no se recupera | Contrapresión, prioridad y trabajo constante. El servicio chico tira del trabajo a su ritmo, en vez de que el grande lo inunde | David Yanacek, *Avoiding insurmountable queue backlogs*. Joe Magerramov, *Putting the smaller service in control* |
| No usar un plan B no ensayado | El camino de reserva se ejecuta justo cuando todo está mal, y casi nunca se prueba | Amazon prefiere no tener fallback. Si hace falta, el camino de reserva se opera y se prueba como el principal | Colm MacCárthaigh, *Avoiding fallback in distributed systems*. Resumen en el [blog](https://aws.amazon.com/blogs/architecture/reinvent-2019-introducing-the-amazon-builders-library-part-ii/), diciembre de 2019 |
| Aislar el golpe | Un cliente o una celda no puede llevarse a los demás | Shuffle-sharding, celdas, y estabilidad estática entre zonas de disponibilidad: la capacidad de sobrevivir una zona ya está desplegada, no se pide en el momento de la falla | Colm MacCárthaigh y Joe Magerramov, Builders' Library |
| Well-Architected, pilar de fiabilidad | La forma estándar, ya no el caso | Cuatro áreas: cimientos (cuotas y red), arquitectura de la carga, cambio, y manejo de la falla. La resiliencia es recuperarse, conseguir capacidad y absorber un error transitorio | [Reliability](https://docs.aws.amazon.com/wellarchitected/latest/framework/reliability.html). El PDF del pilar está fechado el 6 de noviembre de 2024 |

Werner Vogels aclara que Dynamo no se expone como servicio externo. Técnicas del mismo estilo alimentan partes de AWS, entre ellas S3. [La nota](https://www.allthingsdistributed.com/2007/10/amazons_dynamo.html), 2 de octubre de 2007.

### Apple

Apple no publica un documento del camino de un request de sus servicios al usuario comparable a TAO, Dynamo o Maglev. Lo que hay es un paper de entrenamiento y una charla de plataforma. No alcanza para describir iCloud, la App Store o Apple Music como arquitectura de producción.

| Fuente | Qué dice | Qué no dice |
| --- | --- | --- |
| [AXLearn](https://machinelearning.apple.com/research/axlearn), Apple Machine Learning Research | Sistema de entrenamiento en producción. Interfaces internas estrictas para poder armar el modelo sobre hardware heterogéneo. El rendimiento queda a la par de otros sistemas del estado del arte. Integrar RoPE en cientos de módulos les llevó 10 líneas, contra cientos en otros sistemas | No describe el servicio que atiende a un dispositivo |
| Charla de Alena Prokharchyk, ingeniera de Apple, [KubeCon](https://www.youtube.com/watch?v=Tx8qXC-U3KM) | Mesos llevaba más de cinco años, con un orquestador interno llamado JRvis. El orquestador se volvió el cuello de botella para delegar. Eligieron Kubernetes porque el almacenamiento, el runtime y la red pasan a ser un plugin. El objetivo declarado era que la mayoría de las cargas de Apple corrieran en Kubernetes | Es una transcripción de charla, no un paper. No da números de pedidos, latencia ni topología del camino al usuario |
| [MLX y JACCL](https://developer.apple.com/videos/play/wwdc2026/233/), WWDC | Comunicación colectiva para entrenamiento e inferencia entre Macs, con RDMA sobre Thunderbolt 5. Paralelismo de pipeline (parte el modelo por capas) o de tensores (lo parte a lo ancho) | Es la pila para cómputo distribuido en Apple Silicon, no la infraestructura de los servicios de Apple |

### Netflix

Netflix separa el control, que vive en AWS, del video, que vive en aparatos propios cerca del usuario. El borde que sí está en la nube es Zuul.

| Sistema | Qué problema cierra | Cómo | Fuente |
| --- | --- | --- | --- |
| Zuul 2 | Toda entrada externa, y parte de la interna, necesita autenticar, enrutar, medir y proteger el origen | Gateway sobre Netty. Los filtros de entrada autentican y enrutan. El filtro de extremo responde o proxya al origen. Los de salida comprimen y miden. Más de 80 clusters, hacia unos 100 clusters de origen, más de 1 millón de pedidos por segundo. En 2018, 125 millones de miembros | [Open sourcing Zuul 2](https://netflixtechblog.com/open-sourcing-zuul-2-82ea476cb2b3), 21 de mayo de 2018 |
| Zuul y el origen enfermo | Una instancia fría o una con muchos errores se come reintentos y empeora | Una instancia nueva recibe menos tráfico hasta entrar en calor. Si el origen entero tiene error alto, se frenan los reintentos de los dispositivos y los internos. Las fallas seguidas de una instancia la sacan de rotación un rato. Hystrix envuelve la llamada al origen. Ribbon reparte | La misma nota, y [How We Use Zuul At Netflix](https://github.com/netflix/zuul/wiki/How-We-Use-Zuul-At-Netflix) |
| EVCache | La caché de aplicación tiene que sobrevivir la caída de una zona y de una región, y no cabe toda en RAM | Memcached partido y replicado. El cliente sabe la topología y lee en su zona. La escritura va a todas las réplicas. Hay una variante con datos en NVMe y metadatos en RAM, porque tener cientos de terabytes o petabytes en RAM no cierra en costo | [De RAM a SSD](https://netflixtechblog.com/evolution-of-application-data-caching-from-ram-to-ssd-a33d6fa7a690), 12 de julio de 2018. Los números de escala salen de la charla [re:Invent 2021](https://www.youtube.com/watch?v=MtGYgilaPgo), no de un paper: 3 regiones, unos 160 clusters, decenas de miles de servidores, unos 15 millones de replicaciones por segundo, más de 350 millones de pedidos por segundo, 1,4 billones de ítems, unos 14 PB |
| Open Connect | El catálogo no entra en el borde, y un CDN que solo llena cuando alguien pide el video satura el tránsito de subida | Aparatos propios (OCA) en puntos de intercambio y dentro de la red del ISP. Guardan el video y lo sirven por HTTP. No guardan datos del miembro. Reportan salud al plano de control en AWS. El llenado es dirigido: se preposiciona lo popular. En 2016 un servidor flash daba unos 100 Gbps con hasta 18 TB, y la mayoría en producción daba 40 Gbps con 12 TB. El reparto heterogéneo (HCA) usa dos anillos de hashing para cumplir a la vez con el disco y con el caudal | [Open Connect Overview](https://openconnect.netflix.com/Open-Connect-Overview.pdf). [Distributing content](https://netflixtechblog.com/distributing-content-to-open-connect-3e3e391d4dc9), 12 de diciembre de 2017 |

### Google

Google publica la pila de abajo hacia arriba: máquinas, archivos, tabla, base global, balanceador. El libro de SRE es el manual de operación.

| Sistema | Qué problema cierra | Cómo | Fuente |
| --- | --- | --- | --- |
| Borg | Un cluster de decenas de miles de máquinas corre cientos de miles de trabajos, de servicio y de lote, y un proceso solo no alcanza para el tráfico | El trabajo declara CPU y RAM. Borg empaqueta, admite y aísla. Si una tarea se pasa de lo pedido, la mata y la reinicia. No pone todas las tareas de un trabajo en el mismo rack. El nombre (BNS) es estable; la IP no | [SRE, capítulo del entorno de producción](https://sre.google/sre-book/production-environment/). Paper: [Large-scale cluster management at Google with Borg](https://research.google/pubs/large-scale-cluster-management-at-google-with-borg/) |
| Colossus, Bigtable, Spanner | Hace falta archivo de cluster, tabla enorme y, a veces, consistencia global | D es el disco de cada máquina. Colossus, sucesor de GFS, arma el sistema de archivos con replicación. Bigtable es un mapa ordenado, ralo, indexado por fila, columna y timestamp. Spanner ofrece una interfaz tipo SQL con consistencia entre datacenters | El mismo capítulo de SRE. [Bigtable, OSDI 2006](https://static.googleusercontent.com/media/research.google.com/en/us/archive/bigtable-osdi06.pdf): petabytes en miles de servidores, usado por más de sesenta productos, con clusters de un puñado a miles de servidores y hasta cientos de terabytes. Spanner está citado como [Cor12](https://sre.google/sre-book/bibliography/) |
| Maglev | El balanceo de red no puede depender de un aparato especial ni de un rack fijo | Balanceador de software en Linux común. Los routers reparten con ECMP. Cada Maglev elige el servicio y el destino. Hashing consistente y seguimiento de conexión para que un corte no rompa la conexión. Una máquina satura un enlace de 10 Gbps con paquetes chicos. En servicio desde 2008, también para Google Cloud | [NSDI 2016](https://www.usenix.org/sites/default/files/nsdi16-paper-eisenbud.pdf) |
| Fiabilidad como objetivo, no como 100 % | Perseguir el 100 % sale caro y frena el cambio | El hueco entre 100 % y el objetivo (por ejemplo 99,99 %) es el presupuesto de error. Se prioriza el componente crítico. Se prueba el failover de región, el rollback y la restauración | [Pilar de fiabilidad](https://docs.cloud.google.com/architecture/framework/reliability), revisado el 27 de octubre de 2026. [Objetivos realistas](https://docs.cloud.google.com/architecture/framework/reliability/set-targets). [Patrones de apps escalables](https://docs.cloud.google.com/architecture/scalable-and-resilient-apps) |

## Formas de resolver, y la forma estándar

La forma inteligente sale de un sistema que ya se rompió en producción. La forma estándar es el mismo remedio, escrito para quien no opera ese sistema. Las dos están en la tabla. La caja es la del laboratorio.

| Problema | Forma que ya corrió | Forma estándar escrita | Caja |
| --- | --- | --- | --- |
| La base no aguanta la lectura repetida | Meta pone memcache al costado de MySQL. Netflix parte y replica EVCache, y lee en la zona local | Azure describe [Cache-Aside](https://learn.microsoft.com/en-us/azure/well-architected/reliability/design-patterns): se llena en el miss y, si la caché falla, se puede ir al origen. Ese origen hay que tenerlo ensayado; Amazon desaconseja el fallback que solo existe en el papel | Caché |
| La caché y la base se desfasan | TAO: un líder serializa la escritura y el seguidor de origen se entera en el acto. El resto, por invalidación | No hay un estándar de diez nueves. El patrón publicado es invalidar o aceptar una ventana de desfase, y medirlo | Caché, base |
| El video o el objeto estático viaja de más | Netflix preposiciona lo popular en el aparato del ISP. Google llena la caché de borde solo cuando alguien pide el objeto, y lo puede echar aunque no haya vencido | [Cloud CDN](https://docs.cloud.google.com/cdn/docs/overview): el hit lo responde el borde; el miss sigue al origen. [Azure Front Door](https://learn.microsoft.com/en-us/azure/frontdoor/front-door-overview): más de 118 bordes en 100 áreas metropolitanas, y la nota de Microsoft dice que la latencia puede mejorar hasta tres veces | CDN |
| Un destino caído sigue recibiendo pedidos | Zuul mide el error por origen y por instancia, saca a la instancia mala y frena el reintento si el servicio entero está mal | [Circuit Breaker](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker) de Azure: pasado un umbral se deja de llamar y después se prueba de nuevo. Hystrix, en el uso de Zuul, es la misma idea del lado de Netflix | Gateway, cable |
| El reintento amplifica la falla | Amazon exige timeout, espera exponencial con jitter, e idempotencia | [Transient fault handling](https://learn.microsoft.com/en-us/azure/architecture/best-practices/transient-faults): el reintento es para la falla breve. Si se reintenta una falla firme, la cascada sube de nivel | Cable |
| Llega más de lo que se puede atender | Amazon rechaza de más temprano (load shedding). Zuul puede devolver una respuesta estática desde el filtro de extremo | El pilar de fiabilidad de AWS pide diseñar la interacción para prevenir y para aguantar la falla. El gateway del laboratorio hace esa parte: el exceso no sigue | Gateway |
| El trabajo puede esperar y el cliente no | Amazon trata el backlog como un riesgo: si crece más rápido de lo que se drena, no se recupera. El que consume marca el ritmo | [Queue-Based Load Leveling](https://learn.microsoft.com/en-us/azure/architecture/patterns/) y [Competing Consumers](https://learn.microsoft.com/en-us/azure/well-architected/reliability/design-patterns) en Azure: la cola absorbe el pico y varios consumidores la vacían | Cola, worker |
| Una réplica de menos no puede tumbar el servicio | Borg corre varias tareas y las reparte entre dominios de falla. Dynamo replica con quorum. RDS y Cloud SQL ofrecen un standby en otra zona | [Bulkhead](https://learn.microsoft.com/en-us/azure/architecture/patterns/bulkhead): partir las instancias para que el golpe quede en un grupo. Estabilidad estática de Amazon: la capacidad de la zona que falta ya está desplegada | Servicio, base |
| El balanceador manda a un destino muerto | Maglev sigue la conexión y usa hashing consistente para no rearmar todo ante un corte. El ALB saca de rotación al destino que no pasa el health check | [Application Load Balancer](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/introduction.html): ronda o menor número de pedidos en vuelo, solo hacia destinos sanos | Balanceador |
| El 100 % de disponibilidad como objetivo | Google trata el hueco hasta el 100 % como presupuesto de error. Amazon publica planos de datos por encima de cinco nueves con trabajo constante y celdas | Los tres marcos (AWS, Google Cloud, Azure) piden un objetivo explícito, prueba de recuperación y un análisis después de la falla | El ensayo, no una caja |

## Componentes de las tres nubes

Estas son las fichas de los componentes que el laboratorio mapea al exportar. La característica copiada es la que cambia capacidad, réplicas, latencia o el modo de fallar. El precio numérico no se copia: depende de la región y del día, y cada ficha enlaza la página de precios.

Google Cloud es el nombre del producto. No hay una segunda nube de Google en este archivo.

### Servicio y worker

La réplica del laboratorio es una tarea o una instancia. La capacidad en pedidos por segundo no la publica el proveedor: la da el tamaño elegido y el código.

**AWS. Amazon ECS sobre Fargate.** Una tarea declara CPU y memoria en el nivel de la tarea. Esos dos valores son obligatorios y tienen que salir de la tabla. El servicio corre N tareas. Linux y, en los tamaños chicos y medianos, Windows.

| CPU | Memoria | Sistema |
| --- | --- | --- |
| 0,25 vCPU | 512 MiB, 1 GB, 2 GB | Linux |
| 0,5 vCPU | 1 a 4 GB, de a 1 GB | Linux |
| 1 vCPU | 2 a 8 GB, de a 1 GB | Linux, Windows |
| 2 vCPU | 4 a 16 GB, de a 1 GB | Linux, Windows |
| 4 vCPU | 8 a 30 GB, de a 1 GB | Linux, Windows |
| 8 vCPU | 16 a 60 GB, de a 4 GB | Linux, plataforma 1.4.0 o posterior |
| 16 vCPU | 32 a 120 GB, de a 8 GB | Linux, plataforma 1.4.0 o posterior |
| 32 vCPU | 60, 120 o 244 GB | Linux, plataforma 1.4.0 o posterior. Anunciado el 5 de junio de 2026 para x86 y ARM, también en Fargate Spot |

El límite de archivos abiertos (`nofile`) viene en 65535 y puede subirse hasta 1048576. Windows en Fargate no aplica `ulimits`.

Fuentes: [parámetros de la tarea](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html), [diferencias de Fargate](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-tasks-services.html), [anuncio de 32 vCPU](https://aws.amazon.com/about-aws/whats-new/2026/06/amazon-ecs-fargate-32vcpu/), [precios](https://aws.amazon.com/fargate/pricing/).

**Google Cloud. Cloud Run.** Cada instancia tiene un tope de CPU y de memoria. El default es 1 vCPU y 512 MiB. La concurrencia default es 80 pedidos por instancia. El máximo configurable por instancia es 1000; por debajo de 1 vCPU la concurrencia queda en 1. El máximo de instancias default del servicio es 100 por proyecto y región, y se puede pedir más. El tope real es el mínimo entre esa cuota, la CPU regional dividida por la CPU de la instancia, y la memoria regional dividida por la memoria de la instancia. Si no hay instancia libre, Cloud Run espera hasta 30 segundos y después falla el pedido.

| vCPU | Memoria que corresponde |
| --- | --- |
| 0,08 | hasta 512 MiB |
| 0,5 | hasta 1 GiB |
| 1 | hasta 4 GiB |
| 2 | hasta 8 GiB |
| 4 | 2 a 16 GiB |
| 6 | 4 a 24 GiB |
| 8 | 4 a 32 GiB |

Por encima de 1 vCPU el valor es entero. El máximo es 8 vCPU y 32 GiB, y no se aumenta. Por debajo de 512 MiB de memoria hace falta el entorno de primera generación. Memoria mínima: 128 MiB en primera generación, 512 MiB en segunda.

Fuentes: [cuotas](https://docs.cloud.google.com/run/quotas), revisadas el 16 de diciembre de 2026. [CPU](https://docs.cloud.google.com/run/docs/configuring/services/cpu), [memoria](https://docs.cloud.google.com/run/docs/configuring/services/memory-limits), [concurrencia](https://docs.cloud.google.com/run/docs/configuring/concurrency), [máximo de instancias](https://docs.cloud.google.com/run/docs/configuring/max-instances-limits).

**Azure. Container Apps.** Escala horizontal por réplicas, con KEDA. Los límites:

| Límite | Default | Mínimo | Máximo configurable |
| --- | --- | --- | --- |
| Réplicas mínimas por revisión | 0 | 0 | 1000 |
| Réplicas máximas por revisión | 10 | 1 | 1000 |

Sin regla, la regla default es HTTP, de 0 a 10 réplicas. El sondeo es cada 30 segundos. La ventana para bajar es 300 segundos. La subida va de a 1, 4, 8, 16, 32 réplicas hasta el máximo. La fórmula es `ceil(métrica actual / métrica objetivo)`.

En el plan Consumption, CPU y memoria de todos los contenedores de la app tienen que caer en una combinación fija. De 0,25 vCPU y 0,5 Gi hasta 4 vCPU y 8 Gi, de a 0,25 vCPU y 0,5 Gi. Un entorno solo Consumption queda en 2 núcleos y 4 Gi. Los perfiles Dedicated van por nodo: propósito general D4–D32 (4–32 vCPU, 16–128 GiB) y optimizado en memoria E4–E32 (4–32 vCPU, 32–256 GiB).

Fuentes: [escala](https://learn.microsoft.com/en-us/azure/container-apps/scale-app), actualizado el 20 de mayo de 2026. [contenedores](https://learn.microsoft.com/en-us/azure/container-apps/containers). [perfiles](https://learn.microsoft.com/en-us/azure/container-apps/workload-profiles-overview).

### Base

Las tres son PostgreSQL administrado. Ninguna entrega la capacidad en pedidos por segundo: la entrega en clase de cómputo, almacenamiento e IOPS. La escritura rinde menos que la lectura cuando se agrega una réplica de lectura o un standby, porque la réplica absorbe lecturas y el primario sigue con las escrituras.

**AWS. RDS for PostgreSQL.** Instancia en una VPC, con Multi-AZ, réplicas de lectura, IOPS provisionadas, backups y restauración a un punto en el tiempo. No hay acceso al host por SSH ni Telnet. El cliente es uno de PostgreSQL (`psql`, pgAdmin). Las versiones concretas están en la página de versiones, no en la introducción.

Fuente: [Amazon RDS for PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_PostgreSQL.html).

**Google Cloud. Cloud SQL for PostgreSQL.** Cada instancia es una VM con el motor y unos agentes. El dato vive en un disco persistente. La alta disponibilidad agrega una VM de reserva en otra zona, con la misma configuración. Hay IP fija. El mantenimiento del sistema se parte en tres: hardware (sin corte, por live migration), agentes (en línea) y motor o sistema operativo (con reinicio, en una ventana). La edición Enterprise Plus puede bajar ese corte a menos de un segundo. El precio depende de GiB de disco, cantidad de CPU, memoria, región, tráfico que sale e IPs.

Fuente: [introducción](https://docs.cloud.google.com/sql/docs/postgres/introduction), actualizada el 17 de diciembre de 2026.

**Azure. Azure Database for PostgreSQL, flexible server.** El motor corre en un contenedor dentro de una VM Linux. El archivo está en almacenamiento de Azure, con tres copias síncronas locales. La alta disponibilidad entre zonas arma un standby caliente en otra zona de la misma región y replica en forma síncrona, con el objetivo de no perder datos. El backup default dura 7 días y puede llegar a 35. Cifrado en reposo AES-256 y TLS 1.2 o posterior, forzado. Tres pisos de cómputo: Burstable, General Purpose y Memory Optimized. Se puede frenar el servidor; a los 7 días hay que prenderlo. PgBouncer viene integrado, en el puerto 6432 (8432 en clusters elásticos). La matriz de qué SKU existe en cada región es larga y está en la página de resumen; no se copia acá.

Fuente: [resumen](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/overview), actualizado el 18 de noviembre de 2026.

### Caché

**AWS. ElastiCache, Redis OSS.** El tamaño es el nodo. La generación vigente se parte en propósito general (`cache.m*`), optimizada en memoria (`cache.r*`) y con ráfaga (`cache.t*`). En la tabla leída, la memoria va de 0,50 GiB (`cache.t4g.micro`, `cache.t3.micro`) a 635,61 GiB (`cache.r5.24xlarge`). El ancho de banda de base va, en la familia m7g, de 0,937 Gbps (large, 6,38 GiB) a 30 Gbps (16xlarge, 209,55 GiB). A partir de ciertos tamaños hay I/O ampliado, descarga de TLS y multiplexado, según la versión de Redis. La tabla completa de cada tipo está en la fuente y no se reproduce fila por fila.

Fuente: [tipos de nodo](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/CacheNodes.SupportedTypes.html). Cómo elegir: [tamaño](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/CacheNodes.SelectSize.html).

**Google Cloud. Memorystore for Redis.** Dos pisos. No se puede pasar de Basic a Standard en el lugar: hay que exportar e importar.

| | Basic | Standard | Standard con réplicas de lectura |
| --- | --- | --- | --- |
| Qué es | Un nodo. La caché es efímera | Réplica y failover automático | Lo anterior, más lecturas repartidas |
| Tamaño máximo del primario | 300 GB | 300 GB | 300 GB |
| Red máxima | 16 Gbps | 16 Gbps | 16 Gbps de escritura. La lectura es 16 Gbps por nodo |
| Réplicas entre zonas | No | Sí | Sí |
| Failover automático | No | Sí | Sí |
| Cifrado en tránsito | Sí | Sí | Sí |

Los hilos de I/O aparecen en instancias M3 o mayores con Redis 6.x. Las instantáneas RDB vienen prendidas por default si la instancia se crea desde la consola.

Fuentes: [pisos](https://docs.cloud.google.com/memorystore/docs/redis/redis-tiers), 10 de diciembre de 2026. [resumen](https://docs.cloud.google.com/memorystore/docs/redis/memorystore-for-redis-overview).

**Azure. Azure Cache for Redis.** Cinco pisos. Los números salen de la página de precios, que es donde Microsoft publica la comparación.

| | Basic | Standard | Premium | Enterprise | Enterprise Flash |
| --- | --- | --- | --- | --- | --- |
| Memoria | 250 MB–53 GB | 250 MB–53 GB | 6 GB–120 GB | 1 GB–400 GB | 384 GB–1,5 TB |
| Disponibilidad publicada | sin SLA | 99,9 % | hasta 99,9 % | hasta 99,999 % | hasta 99,999 % |
| Réplica y failover | no | sí | sí | sí | sí |
| Zona | no | no | disponible | disponible | disponible |
| Persistencia | no | no | sí | sí | sí |
| Cluster | no | no | sí | sí | sí |
| Geo-replicación | no | no | pasiva | activa | activa |
| Conexiones de cliente | 256–20.000 | 256–20.000 | 7.500–40.000 | 16.667–180.000 | 50.000 |

Fuente: [precios y comparación de pisos](https://azure.microsoft.com/en-us/pricing/details/cache/).

### Cola

**AWS. SQS.** Cola estándar o FIFO. En vuelo, el default es 120.000 mensajes por cola, en las dos. En FIFO, el throughput con batch es 3.000 transacciones por segundo, no ajustable. El FIFO de alto throughput con batch llega a 700.000 en US East (N. Virginia), US West (Oregon) y Europe (Ireland); 180.000 en Europe (Frankfurt) y US East (Ohio); 90.000 en Mumbai, Singapore, Sydney y Tokyo; 45.000 en London y São Paulo; 24.000 en el resto. Esos topes de alto throughput no se piden: ya están.

Fuentes: [cuotas](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-quotas.html) y [endpoints y cuotas](https://docs.aws.amazon.com/general/latest/gr/sqs-service.html).

**Google Cloud. Pub/Sub.** El throughput se mide en unidades de 1 kB e incluye el `message_id` generado. Por región, en el default:

| Cuota | Región grande | Región mediana | Región chica |
| --- | --- | --- | --- |
| Publicar | 4 GB/s | 800 MB/s | 200 MB/s |
| Suscriptor pull | 4 GB/s | 800 MB/s | 400 MB/s |
| Ack | 4 GB/s | 800 MB/s | 400 MB/s |
| Push | 440 MB/s | 140 MB/s | 40 MB/s |

Región grande: `europe-west1`, `europe-west4`, `us-central1`, `us-east1`, `us-east4`, `us-west1`, `us-west2`. Región mediana: `asia-east1`, `asia-northeast1`, `asia-southeast1`, `europe-west2`, `europe-west3`. El resto es chica. Un publish con varios mensajes no cobra cuota extra por mensaje: cobra por el tamaño.

Fuente: [cuotas](https://docs.cloud.google.com/pubsub/quotas), 16 de diciembre de 2026.

**Azure. Service Bus.** Por namespace: 1000 namespaces por suscripción y región, 5000 conexiones AMQP concurrentes, 5000 recepciones concurrentes por cola, tópico o suscripción.

| | Basic | Standard | Premium |
| --- | --- | --- | --- |
| Tamaño de cola o tópico | 1–5 GB, u 80 GB si está partido | igual | 80 GB |
| Tamaño del namespace | 400 GB | 400 GB | 1 TB por messaging unit |
| Colas o tópicos | 10.000 | 10.000 | 1.000 por messaging unit, hasta 16.000 por namespace |
| Mensaje | 256 KB | 256 KB | hasta 100 MB por AMQP; hasta 1 MB por HTTP; el batch, 1 MB |

Un mensaje de más de 1 MB cuenta doble en una cola. Premium parte el namespace en 1, 2 o 4 particiones, elegidas al crearlo.

Fuente: [cuotas](https://learn.microsoft.com/en-us/azure/service-bus-messaging/service-bus-quotas), 14 de octubre de 2026.

### CDN

**AWS. CloudFront.** Es la red de borde. Las cuotas numéricas son una lista ajustable y no se copiaron en esta lectura. La ficha viva es [límites de CloudFront](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cloudfront-limits.html).

**Google Cloud. Cloud CDN.** Vive en el mismo frente (GFE) que el Application Load Balancer externo global o el clásico. El hit lo responde el borde. El miss sigue al balanceador y de ahí al origen (VM, bucket, GKE). El llenado es reactivo: no se puede precargar, salvo provocando el pedido. Un objeto en una caché no se copia solo a las otras. La caché echa contenido aunque no haya vencido, porque el espacio es compartido entre proyectos. El hit ratio es el porcentaje de pedidos servidos desde la caché. Cloud Armor puede mirar todo el tráfico antes de la búsqueda en caché, o solo el miss. El dato puede quedar en un borde fuera de la región del origen.

Fuente: [resumen](https://docs.cloud.google.com/cdn/docs/overview), 10 de diciembre de 2026.

**Azure. Front Door.** CDN y entrada global. Standard, Premium y Classic, en Azure comercial y en Government. Termina TLS en el borde, habla HTTP/2 e IPv6 de punta a punta, reparte entre orígenes con sondeo de salud, y puede llegar al origen por Private Link. Microsoft publica más de 118 ubicaciones de borde en 100 áreas metropolitanas, y dice que la latencia de la aplicación puede mejorar hasta tres veces. La comparación fina de pisos está en la página de tiers, no en el resumen.

Fuente: [resumen](https://learn.microsoft.com/en-us/azure/frontdoor/front-door-overview), 28 de agosto de 2026. Comparación: [tiers](https://learn.microsoft.com/en-us/azure/frontdoor/understanding-pricing).

### Balanceador

**AWS. Application Load Balancer.** Capa 7. Reparte entre instancias, contenedores e IPs, en una o más zonas, y solo hacia el destino que pasa el health check. El algoritmo default es ronda. La alternativa es el menor número de pedidos en vuelo. Las reglas miran camino, host, encabezado, método, query e IP de origen, en orden de prioridad. Puede autenticar antes de enrutar, registrar una Lambda, y devolver una respuesta fija o una redirección. ECS lo usa registrando el puerto que eligió el scheduler. El precio es por uso.

Fuente: [qué es un ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/introduction.html).

**Google Cloud. Application Load Balancer externo.** Es el frente que Cloud CDN usa: direcciones y puertos de entrada, y los backends que responden. El GFE está en el borde de la red de Google. La guía del producto es [Application Load Balancer](https://docs.cloud.google.com/load-balancing/docs/application-load-balancer). Maglev es el balanceador de red de más abajo, descrito en el caso de Google, no este producto.

**Azure. Application Gateway.** Balanceador de capa 7, distinto de Front Door (global, con caché) y del Load Balancer (capa 4). La guía es [Application Gateway](https://learn.microsoft.com/en-us/azure/application-gateway/overview). En esta lectura no se copiaron cuotas numéricas de esa página.

### Gateway

**AWS. API Gateway.** El tope default, por cuenta y región, sumando HTTP, REST, WebSocket y callbacks, es 10.000 pedidos por segundo, con un balde de ráfaga de hasta 5.000. Se puede pedir más el ritmo sostenido. La ráfaga la fija el equipo del servicio a partir de ese ritmo: el cliente no la pide aparte. En varias regiones nuevas el default baja a 2.500 por segundo y 1.250 de ráfaga (Ciudad del Cabo, Milán, Yakarta, Emiratos, Hyderabad, Melbourne, España, Zúrich, Tel Aviv, Calgary, Malasia, Tailandia y México central).

Fuente: [cuotas](https://docs.aws.amazon.com/apigateway/latest/developerguide/limits.html).

**Google Cloud. API Gateway.** La guía del producto es [About API Gateway](https://docs.cloud.google.com/api-gateway/docs/about-api-gateway). En esta lectura no se copió una tabla de cuotas.

**Azure. API Management.** Es el producto de fachada para APIs, distinto de Front Door y de Application Gateway. La guía es [conceptos](https://learn.microsoft.com/en-us/azure/api-management/api-management-key-concepts). En esta lectura no se copió una tabla de cuotas.

## Qué queda afuera a propósito

- El precio en dólares, en este cuaderno. Cambia por región y por día. La lista que usa el laboratorio está en `api/app/prices.json`, con la fecha de lectura, y no se copia acá.
- La tabla completa de nodos de ElastiCache y la matriz de regiones de PostgreSQL en Azure. Están en los enlaces, y copiarlas las deja viejas el día que el proveedor agrega un SKU.
- Cualquier número de Apple sobre el camino de un request de usuario. No apareció en una fuente de Apple.
- Los resúmenes de terceros. Si un dato no está en la página citada, no está en este archivo.
