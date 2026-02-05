let menuVisible = false;
//Función que oculta o muestra el menu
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
        habilidades[6].classList.add("dedicacion");
        habilidades[7].classList.add("proyect");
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

// Logic to download as PDF
// Logic to download as PDF
document.getElementById('downloadButton').addEventListener('click', function () {
    // 1. Create a temporary container for the PDF content
    const element = document.createElement('div');
    element.style.width = '800px'; // Fixed width for consistency
    element.style.padding = '20px';
    element.style.fontFamily = 'Arial, sans-serif';
    element.style.color = '#333';
    element.style.backgroundColor = '#fff';

    // IMPORTANT: Position off-screen but valid in DOM
    element.style.position = 'absolute';
    element.style.left = '-9999px';
    element.style.top = '0';

    // 2. Build the HTML structure
    element.innerHTML = `
        <div style="text-align: center; border-bottom: 5px solid #C3B9EA; padding-bottom: 20px; margin-bottom: 20px; background-color: #F2F0F7;">
            <h1 style="color: #2D1E5F; margin: 0; font-size: 28px; font-family: 'Arial Black', sans-serif; text-transform: uppercase; letter-spacing: 2px;">Nicolas Torres Bustillo</h1>
            <h2 style="color: #A698DE; margin: 5px 0 10px; font-weight: bold; font-size: 18px;">Ingeniero de Sistemas - En Proceso</h2>
            <div style="font-size: 13px; color: #1A1A1A;">
                <p style="margin: 5px;">
                    <strong>Email:</strong> torrrrnicolas@gmail.com | 
                    <strong>Tel:</strong> 323 3975098
                </p>
                <p style="margin: 5px;">Olaya, Sector 11 de Noviembre, Cartagena</p>
            </div>
        </div>

        <div style="display: flex; gap: 30px;">
            <!-- Column 1 -->
            <div style="flex: 1;">
                <div style="margin-bottom: 25px;">
                    <h3 style="background: #2D1E5F; color: #F2F0F7; padding: 10px; font-size: 14px; margin-top: 0; text-transform: uppercase; border: 2px solid #1A1A1A;">Tecnologías</h3>
                    <ul style="list-style: none; padding: 0;">
                        <li style="margin-bottom: 12px;">
                            <div style="display: flex; justify-content: space-between; font-weight: bold; font-size: 12px; margin-bottom: 4px;">
                                <span>JavaScript</span> <span>80%</span>
                            </div>
                            <div style="background: #fff; height: 12px; width: 100%; border: 1px solid #1A1A1A;">
                                <div style="background: #C3B9EA; height: 100%; width: 80%;"></div>
                            </div>
                        </li>
                        <li style="margin-bottom: 12px;">
                            <div style="display: flex; justify-content: space-between; font-weight: bold; font-size: 12px; margin-bottom: 4px;">
                                <span>PHP</span> <span>70%</span>
                            </div>
                            <div style="background: #fff; height: 12px; width: 100%; border: 1px solid #1A1A1A;">
                                <div style="background: #C3B9EA; height: 100%; width: 70%;"></div>
                            </div>
                        </li>
                    </ul>
                </div>
            </div>

            <!-- Column 2 -->
            <div style="flex: 1.5;">
                <div style="margin-bottom: 25px;">
                    <h3 style="background: #C3B9EA; color: #2D1E5F; padding: 10px; font-size: 14px; margin-top: 0; text-transform: uppercase; border: 2px solid #1A1A1A;">Perfil Profesional</h3>
                    <p style="line-height: 1.6; text-align: justify; font-size: 14px; color: #1A1A1A; background: #fff; padding: 10px; border-left: 5px solid #2D1E5F;">
                        Desarrollador web apasionado con experiencia en creación de interfaces modernas. 
                        Me especializo en diseño creativo y soluciones funcionales. Siempre buscando aprender 
                        nuevas tecnologías y mejorar mis habilidades en el desarrollo de software.
                    </p>
                </div>
            </div>
        </div>
        
        <div style="text-align: center; margin-top: 30px; border-top: 2px dashed #C3B9EA; padding-top: 10px; font-size: 10px; color: #A698DE; text-transform: uppercase;">
            Pixel Style Portfolio CV
        </div>
    `;

    // Append to body is CRITICAL for html2canvas to render correctly
    document.body.appendChild(element);

    // 3. Generate PDF
    const opt = {
        margin: 0.5,
        filename: 'Hoja_de_Vida_Nicolas_Torres.pdf',
        image: { type: 'jpeg', quality: 0.98 },
        html2canvas: { scale: 2, useCORS: true },
        jsPDF: { unit: 'in', format: 'letter', orientation: 'portrait' }
    };

    const btn = document.getElementById('downloadButton');
    const originalText = btn.innerHTML;
    btn.innerHTML = 'Generando...';

    // Wait a brief moment to ensure DOM render
    setTimeout(() => {
        html2pdf().from(element).set(opt).save().then(() => {
            btn.innerHTML = originalText;
            document.body.removeChild(element); // Clean up
        }).catch(err => {
            console.error(err);
            btn.innerHTML = originalText;
            alert("Error al generar PDF.");
            document.body.removeChild(element); // Clean up on error too
        });
    }, 500);
});