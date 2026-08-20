let menuVisible = false;
//FunciÃ³n que oculta o muestra el menu
function mostrarOcultarMenu() {
    if (menuVisible) {
        document.getElementById("nav").classList = "";
        menuVisible = false;
    } else {
        document.getElementById("nav").classList = "responsive";
        menuVisible = true;
    }
}

function seleccionar() {
    //oculto el menu una vez que selecciono una opcion
    document.getElementById("nav").classList = "";
    menuVisible = false;
}
//Funcion que aplica las animaciones de las habilidades
function efectoHabilidades() {
    var skills = document.getElementById("skills");
    var distancia_skills = window.innerHeight - skills.getBoundingClientRect().top;
    if (distancia_skills >= 300) {
        let habilidades = document.getElementsByClassName("progreso");
        habilidades[0].classList.add("htmlcss");
        habilidades[1].classList.add("python");
        habilidades[2].classList.add("ia");
        habilidades[3].classList.add("comunicacion");
        habilidades[4].classList.add("trabajo");
        habilidades[5].classList.add("creatividad");
    }
}

// Reveal sections on scroll
const revealSections = () => {
    const sections = document.querySelectorAll('.sobremi, .skills, .curriculum, .portfolio, .contacto');
    sections.forEach(section => {
        const sectionTop = section.getBoundingClientRect().top;
        const windowHeight = window.innerHeight;
        if (sectionTop < windowHeight * 0.85) {
            section.classList.add('aparecer');
        }
    });
};

//detecto el scrolling para aplicar la animacion de la barra de habilidades
window.onscroll = function () {
    efectoHabilidades();
    revealSections();
}

// Trigger initial reveal
window.onload = function () {
    revealSections();
}

// Descarga del CV: el botón abre el selector de idioma (ES / EN)
const botonCV = document.getElementById('downloadButton');
const modalCV = document.getElementById('cvModal');

if (botonCV && modalCV) {
    const abrirModalCV = () => {
        modalCV.classList.add('activo');
        modalCV.setAttribute('aria-hidden', 'false');
        document.body.style.overflow = 'hidden';
        modalCV.querySelector('.btn-style').focus();
    };

    const cerrarModalCV = () => {
        modalCV.classList.remove('activo');
        modalCV.setAttribute('aria-hidden', 'true');
        document.body.style.overflow = '';
    };

    botonCV.addEventListener('click', abrirModalCV);
    document.getElementById('cvModalCerrar').addEventListener('click', cerrarModalCV);

    //cierro al hacer click fuera de la caja o al elegir un idioma
    modalCV.addEventListener('click', (e) => {
        if (e.target === modalCV || e.target.closest('.cv-opciones .btn-style')) {
            cerrarModalCV();
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') cerrarModalCV();
    });
}

