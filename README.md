# AMANECER++

AMANECER++ descarga con un solo comando el material de todos los cursos de Blackboard de la
Universidad de Lima, con sus carpetas y subcarpetas, y las grabaciones de Zoom de cada curso. Cada
corrida trae solo lo nuevo, porque salta lo que ya está en el disco con el mismo tamaño, así que se
puede repetir cada semana.

Cada persona entra con su propia cuenta. La sesión se guarda solo en su computadora y no sale de
ella salvo hacia Blackboard y Zoom. Los archivos van al Banco Integral compartido o a una carpeta
personal, que en macOS queda dentro de Google Drive si está instalado.

## Requisitos

1. Python 3.10 o superior. En Windows se instala desde https://www.python.org/downloads/ con la
   casilla «Add python.exe to PATH» marcada.
2. Google Chrome, porque el inicio de sesión se hace en una ventana de Chrome.
3. Una cuenta de la ULima con acceso a Blackboard y su MFA a la mano.
4. Espacio en disco. Las grabaciones de un curso ocupan entre 5 GB y 12 GB por semestre.

## Instalación

El repositorio se llama AMENECER y es privado, así que primero se acepta la invitación que llega
por correo de GitHub. Después se descarga con este comando, que pide iniciar sesión en GitHub la
primera vez, o con el botón «Code» y «Download ZIP» de la página del repositorio.

```bash
git clone https://github.com/jeffangeloss/AMENECER.git
cd AMENECER
```

En Windows, Git abre una ventana para iniciar sesión en GitHub. En macOS, GitHub no acepta la
contraseña de la cuenta en la Terminal, así que antes se corre `gh auth login` (de GitHub CLI) o se
usa el ZIP.

En Windows, desde PowerShell, se corre este comando.

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

En macOS o Linux, desde la Terminal, se corre este otro.

```bash
./instalar.sh
```

El instalador agrega las librerías de `requirements.txt` y avisa si falta Python o Chrome, o si la
instalación de las librerías falla.

### Actualizar

Con `git clone`, basta con correr `git pull` en la carpeta. El `.env` y la carpeta `.perfil-chrome`
no están en el repositorio, así que la sesión se conserva. Con el ZIP, se baja el nuevo y se copian
a su carpeta el `.env` y `.perfil-chrome` del anterior, o se inicia sesión otra vez.

## Uso

En Windows el comando es este.

```powershell
powershell -ExecutionPolicy Bypass -File .\bb-todo.ps1
```

En macOS o Linux es este otro.

```bash
./bb-todo.sh
```

La primera vez se abre Chrome con la página de Blackboard. Ahí se inicia sesión con el usuario, la
clave y el MFA, y la ventana se cierra sola cuando cargan los cursos. Desde ese momento el comando
sigue solo y recorre cuatro pasos, que son renovar la sesión, bajar los materiales, bajar las
grabaciones y mostrar un resumen de lo que hay en el disco frente a lo que hay en Blackboard. La
sesión dura semanas, y cuando vence el comando vuelve a abrir Chrome para iniciarla otra vez.

El primer ciclo completo puede tardar varias horas por el peso de las grabaciones. Si se corta, basta
con volver a correr el comando, porque salta lo terminado y sigue con lo que faltó.

### Opciones

Las opciones se agregan al final del comando, por ejemplo
`powershell -ExecutionPolicy Bypass -File .\bb-todo.ps1 --curso DEVOPS` en Windows o
`./bb-todo.sh --curso DEVOPS` en macOS.

| Opción | Qué hace |
| --- | --- |
| `--curso TEXTO` | Procesa solo los cursos cuyo nombre contiene ese texto |
| `--sin-grabaciones` | Baja solo los materiales |
| `--sin-materiales` | Baja solo las grabaciones |
| `--destino RUTA` | Guarda todo en RUTA, sin Banco ni carpeta personal, y omite el resumen final |
| `--local` | Guarda todo en la carpeta `descargas` del repositorio y omite el resumen final |
| `--max-mb N` | Omite los documentos de más de N MB |
| `--login` | Abre Chrome para iniciar sesión aunque la sesión siga vigente |
| `--perfil NOMBRE` | Usa otra cuenta en la misma computadora, con su propio `.env-NOMBRE` y su propia sesión |
| `--entregas` | Baja también tus entregas y guarda la revisión de tus exámenes calificados |

## Dónde quedan los archivos

Quien tiene el Banco como lector, que es el caso de la mayoría, no necesita hacer nada. El comando
detecta que no puede escribir ahí y guarda todo en la carpeta personal, así que no hace falta
instalar Google Drive para escritorio ni crear el acceso directo. Quien ya ve las grabaciones en el
Banco puede ahorrarse decenas de GB con `--sin-grabaciones`.

### Banco Integral compartido

El destino por defecto es el Banco Integral compartido en Google Drive, dentro de la carpeta del
semestre que indica Blackboard, por ejemplo `[2026-2] NOCHE NÁUFRAGA`. Cada curso queda así.

```text
[E.P.L.A.] Banco Integral CIS,CII & DEMÁS/
  [2026-2] NOCHE NÁUFRAGA/
    [2026-2] DEVOPS/
      [Archivos - 1051] NOMBRE DEL PROFESOR/      (misma estructura de Blackboard)
      [Grabaciones - 1051] NOMBRE DEL PROFESOR/   S1.Clase 1 - 27.08.26.mp4 ...
```

La sección y el profesor separan las carpetas, de modo que dos personas en secciones distintas no
mezclan su material y dos personas en la misma sección comparten una sola copia. El nombre completo
del curso sale de `nombres_cursos.json`, y un curso que no figura ahí usa la abreviatura de
Blackboard. Para agregar un curso basta con sumar una línea a ese archivo.

Para usar el Banco hacen falta tres condiciones.

1. Google Drive para escritorio instalado y con sesión iniciada en la cuenta que tiene acceso al
   Banco.
2. Un acceso directo del Banco en «Mi unidad». En drive.google.com, en «Compartido conmigo», se
   hace clic derecho sobre `[E.P.L.A.] Banco Integral CIS,CII & DEMÁS` y se elige «Organizar» y
   «Agregar acceso directo», con «Mi unidad» como destino.
3. Permiso de editor sobre la carpeta del semestre. Con permiso de lector la carpeta se ve, pero no
   admite archivos nuevos.

El comando prueba al inicio si puede escribir en el Banco. Si no lo encuentra o no tiene permiso, lo
avisa y guarda todo en la carpeta personal, sin detenerse. La sección «El archivo .env» explica cómo
indicar otra ubicación del Banco o dejar de usarlo.

### Carpeta personal

Los cursos sin semestre, como los de inducción o los exámenes de inglés, y todo lo que no puede ir
al Banco, van a una carpeta llamada `Blackboard ULIMA`. En Windows se crea en el disco interno con
más espacio libre que no sea C:, sin contar la unidad de Google Drive ni las memorias USB, o en la
carpeta del usuario si no hay otro disco. En macOS va a «Mi unidad» de Google Drive para escritorio
si está instalado, y si no, a la carpeta del usuario. Ahí cada curso tiene su carpeta con la
estructura de Blackboard y sus grabaciones en `Grabaciones`.

Las grabaciones se nombran como `S3.Clase 7 - 09.09.26.mp4`, donde S3 es la semana del curso y 7 el
número de la clase.

### El archivo .env

El primer inicio de sesión crea un archivo `.env` en la carpeta del repositorio. En macOS es un
archivo oculto, que Finder muestra con Cmd+Shift+punto. Además de la sesión, que el comando escribe
solo, acepta estas líneas opcionales.

| Línea | Qué hace |
| --- | --- |
| `BB_DESTINO=RUTA` | Cambia la carpeta personal. Lo que va al Banco sigue yendo al Banco |
| `BB_BANCO=RUTA` | Indica dónde está `[E.P.L.A.] Banco Integral CIS,CII & DEMÁS` si no se encuentra solo |
| `BB_BANCO=no` | No usa el Banco y guarda todo en la carpeta personal |
| `BB_USUARIO=CÓDIGO` | Tu código de alumno o tu usuario del correo. Si la sesión que se abre es de otra cuenta, no se guarda |

`BB_USUARIO` sirve sobre todo en una computadora compartida, donde Chrome puede entrar con la cuenta
de otra persona sin avisar.

## Tus entregas y exámenes

Con la opción `--entregas`, el comando baja lo que cada persona entregó en sus actividades. Para
bajar solo las entregas se agrega `--entregas --sin-materiales --sin-grabaciones`. Eso incluye los archivos subidos, los que van dentro de las
respuestas de un examen, el enunciado adjunto y el archivo corregido que devuelve el profesor. Cada
intento deja además un `resumen.html` con la nota, los comentarios y la retroalimentación.

Un examen o una respuesta escrita no tiene botón de descarga, así que el comando abre la revisión
del intento en Chrome, sin ventana, y la guarda entera como `revision.pdf`, con texto que se puede
buscar, y `revision.mhtml`, más `revision.png` cuando la página no es demasiado alta. Es lo mismo
que hace la extensión GoFullPage, pero para todos los cursos a la vez. Una entrega que trae
archivos no se captura, porque los archivos ya la contienen.

Los archivos subidos y el resumen se bajan apenas se envía el intento. La captura y lo que va
dentro de las respuestas de un examen respetan dos límites. Solo se abren intentos calificados, y
solo cuando la fecha de entrega venció hace más de dos días, para no exponer un examen que otros
siguen rindiendo con prórroga. Una actividad sin fecha de entrega no se captura. Además, el PDF trae
únicamente lo que el profesor deja ver después del envío.

Las entregas son de cada persona y nunca van al Banco. Quedan en la carpeta personal, dentro de
`<curso>/Entregas/<actividad>/Intento N - fecha`, o `Entregas - NOMBRE` con `--perfil NOMBRE`, y el
comando se niega a correr si el destino apunta al Banco.

## Seguridad

El archivo `.env` y la carpeta `.perfil-chrome` guardan la sesión de Blackboard de quien los creó.
Con ellos cualquier persona entra a esa cuenta, así que no se comparten, no se suben a ningún lado y
no se copian a otra computadora. El `.gitignore` del repositorio ya los excluye.

## Uso responsable

El material y las grabaciones son de los docentes y de la Universidad. Cada estudiante baja lo de
sus propios cursos para estudiar, y no los redistribuye ni los publica. El comando deja una pausa
entre pedidos para no sobrecargar Blackboard, y esa pausa no se quita.

## Problemas frecuentes

| Mensaje | Qué hacer |
| --- | --- |
| «No se completo el login a tiempo» | Volver a correr el comando e iniciar sesión dentro de los 5 minutos |
| «No hay sesion guardada o ya vencio» | Ninguna acción. Es normal la primera vez, y el comando abre Chrome solo |
| «Entraste como …, pero este perfil es de …» | Cerrar sesión en la ventana de Chrome y entrar con la cuenta de `BB_USUARIO` |
| «La sesion guardada era de …» o «La sesion era de …» | Ninguna acción si Chrome se abre solo. Si no, correr el comando con `--login` y entrar con la cuenta de `BB_USUARIO` |
| «Sesion vencida» o «No autentico» en las entregas | Volver a correr el comando con `--entregas` |
| «Ningun curso respondio sin ventana» | Ninguna acción. El comando reintenta solo con Chrome visible |
| «FALLA» en algún archivo | Volver a correr el comando, que reintenta lo que faltó |
| PowerShell dice que no puede ejecutar scripts | Usar el comando con `-ExecutionPolicy Bypass` de arriba |

Cada corrida deja su registro completo en la carpeta `logs`, sin los datos de la sesión.
