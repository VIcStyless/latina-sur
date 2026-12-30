// La historia y los trabajos sueltos. Todo inventado: ni las personas, ni las empresas, ni los negocios existen.
#include "Juego/LatinaSurMisiones.h"

using P = ELatinaSurPaso;
using V = ELatinaSurVa;

const TArray<FLatinaSurMision>& ALatinaSurMisiones::Historia()
{
	static const TArray<FLatinaSurMision> Lista = {
		// --- La historia
		{TEXT("taller"), TEXT("El taller"), TEXT("La furgoneta de Loli, la frutera, no pasa de segunda. Sin furgoneta no hay fruta."), 0, TEXT(""), TEXT("taller"), 120, false, {
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Loli"), TEXT("Nuria, hija, que se me ha muerto la furgoneta en la puerta del mercado. Y mañana tengo que ir a por género.")},
				{TEXT("Nuria"), TEXT("¿Muerta, muerta? ¿O muerta de las tuyas?")},
				{TEXT("Loli"), TEXT("Hace un ruido como de cafetera. Ven, anda, y te guardo unos melocotones.")}}},
			{P::Ve, TEXT("Ve al Mercado de Las Águilas"), TEXT("mercado"), 6},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Loli"), TEXT("Ahí la tienes. Ayer vino otra vez el de la Cornisa a decirme que venda el puesto, que esto lo van a tirar.")},
				{TEXT("Nuria"), TEXT("¿Y tú qué le dijiste?")},
				{TEXT("Loli"), TEXT("Que las sandías a uno veinte. Pero esta mañana la furgoneta tenía azúcar en el depósito.")}}},
			{P::Monta, TEXT("Súbete a la furgoneta de Loli"), TEXT("mercado_carga"), 3, 0, 3},
			{P::Puertas, TEXT("Lleva la furgoneta al taller sin destrozarla"), TEXT("al_taller"), 9, 330, 0, 0, V::Coche},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Nuria"), TEXT("Azúcar, sí. Y un cable cortado con alicates. Esto no es una avería, Loli: es una visita.")},
				{TEXT("Loli"), TEXT("Pues que vuelvan, que tengo la fruta madura y muy buena puntería.")}}}}},
		{TEXT("luz"), TEXT("Sin luz en el mercado"), TEXT("Alguien ha dejado a oscuras el mercado. Chispa sabe qué cuadros mirar, y en bici llega antes que nadie."), 1, TEXT("taller"), TEXT("pumptrack"), 150, false, {
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Nuria"), TEXT("Chispa, se ha ido la luz en el mercado y solo en el mercado. A Loli se le está descongelando hasta el genio.")},
				{TEXT("Chispa"), TEXT("Eso son los cuadros de la calle. Tres. Si voy en bici, en cinco minutos están.")}}},
			{P::Monta, TEXT("Coge una bici"), TEXT("pumptrack"), 3, 0, -2},
			{P::Ve, TEXT("Ve al primer cuadro"), TEXT("cuadro1"), 4, 240},
			{P::Espera, TEXT("Rearma el cuadro: quédate a su lado"), TEXT("cuadro1"), 5, 4},
			{P::Ve, TEXT("Ve al segundo cuadro"), TEXT("cuadro2"), 4, 200},
			{P::Espera, TEXT("Rearma el cuadro: quédate a su lado"), TEXT("cuadro2"), 5, 4},
			{P::Ve, TEXT("Ve al tercer cuadro"), TEXT("cuadro3"), 12, 200},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Matón"), TEXT("Eh, tú, el de la bici. Ese cuadro está en obras.")},
				{TEXT("Chispa"), TEXT("¿En obras? Si lo único que han puesto aquí es la mano.")}}},
			{P::Limpia, TEXT("Quítate de encima a los dos matones"), TEXT("cuadro3"), 8, 0, 2, 0, V::APie},
			{P::Espera, TEXT("Rearma el último cuadro"), TEXT("cuadro3"), 5, 4},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Chispa"), TEXT("Ya hay luz. Y uno se ha dejado una tarjeta: «Grupo Cornisa. Pensamos en tu barrio».")},
				{TEXT("Nuria"), TEXT("Pues sí que piensan, sí.")}}}}},
		{TEXT("aceite"), TEXT("Aceite de motor"), TEXT("El coche de Ledesma, el hombre de la Cornisa, sale todas las tardes hacia el mismo sitio. A ver cuál."), 0, TEXT("luz"), TEXT("plaza"), 200, false, {
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Chispa"), TEXT("Ese es Ledesma. Coche oscuro, gafas oscuras y negocios oscuros.")},
				{TEXT("Nuria"), TEXT("Le cambié el aceite el mes pasado. Siempre trae barro rojo en los bajos, y en Aluche no hay barro rojo.")},
				{TEXT("Chispa"), TEXT("Pues síguelo. Pero sin pegarte, que tú conduces como si fueras a apagar un fuego.")}}},
			{P::Monta, TEXT("Súbete a tu coche"), TEXT("plaza_coche"), 3, 0, 0},
			{P::Persigue, TEXT("Sigue a Ledesma sin que te vea y sin perderlo"), TEXT("aerodromo_calle"), 0, 0, 1, 0, V::Coche},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Nuria"), TEXT("Cuatro Vientos. Descarga cajas junto a las avionetas y no son bocadillos.")},
				{TEXT("Nuria"), TEXT("Esto es para Anselmo. Se conoce el aeródromo mejor que su casa.")}}}}},
		{TEXT("mercancia"), TEXT("La mercancía"), TEXT("La Cornisa mueve cajas por el aeródromo. Anselmo va a cruzarse en su camino a trescientos metros de altura."), 2, TEXT("aceite"), TEXT("aerodromo"), 350, false, {
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Nuria"), TEXT("Anselmo, tiran la mercancía desde el aire y la recogen luego. Si llegamos antes, tenemos la prueba.")},
				{TEXT("Anselmo"), TEXT("Treinta años arreglando aviones para que otros se diviertan. Ya era hora.")}}},
			{P::Monta, TEXT("Súbete a la Cierzo 2"), TEXT("aparcamiento1"), 3, 0, -10},
			{P::Puertas, TEXT("Despega y sigue los aros"), TEXT("vuelo_mercancia"), 45, 420, 0, 0, V::Avion},
			{P::Aterriza, TEXT("Aterriza en Cuatro Vientos"), TEXT("pista"), 420},
			{P::Recoge, TEXT("Recoge la caja que ha caído junto a la pista"), TEXT("caja"), 2.5f},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Anselmo"), TEXT("La tengo. Polvos de los que no son para la lavadora, y las facturas con el sello de la Cornisa.")},
				{TEXT("Nuria"), TEXT("No la abras más. Eso va entero a quien tiene que verlo.")},
				{TEXT("Anselmo"), TEXT("Alguien ha dado aviso, y de nosotros. Suenan sirenas.")}}},
			{P::Despista, TEXT("Despista a la policía hasta poder explicarte"), TEXT(""), 0, 0, 2},
			{P::Ve, TEXT("Deja la caja en la biblioteca"), TEXT("biblioteca"), 5},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Benito"), TEXT("Buenas. Las devoluciones, en ese carro.")},
				{TEXT("Anselmo"), TEXT("Esto no es una devolución, Benito. Es un préstamo, y hay que llamar a un juzgado.")}}}}},
		{TEXT("cornisa"), TEXT("La Cornisa"), TEXT("Con la prueba a salvo, a Ledesma le quedan una nave, seis hombres y mucha prisa."), 1, TEXT("mercancia"), TEXT("intercambiador"), 800, false, {
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Nuria"), TEXT("Ledesma lo está quemando todo en la nave del aeródromo. Si arde, no queda nada contra ellos.")},
				{TEXT("Chispa"), TEXT("Pues le corto la luz. Y los papeles me los llevo yo.")}}},
			{P::Recoge, TEXT("Recoge lo que Nuria te ha dejado en el maletero"), TEXT("maletero"), 2.5f, 0, 1, 1},
			{P::Ve, TEXT("Ve a la nave de Cuatro Vientos"), TEXT("nave_fuera"), 14},
			{P::Limpia, TEXT("Abre paso hasta la nave"), TEXT("nave"), 24, 0, 6, 1, V::APie},
			{P::Recoge, TEXT("Coge los papeles antes de que ardan"), TEXT("papeles"), 2.5f, 75},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Ledesma"), TEXT("¿Tú sabes lo que vale ese suelo, chaval? ¿Lo que vale el barrio entero?")},
				{TEXT("Chispa"), TEXT("Claro que lo sé. Por eso no se vende.")}}},
			{P::Despista, TEXT("Escapa de la zona"), TEXT(""), 0, 0, 3},
			{P::Ve, TEXT("Vuelve al mercado con los papeles"), TEXT("mercado"), 6},
			{P::Habla, TEXT(""), TEXT(""), 0, 0, 0, 0, V::Como, {
				{TEXT("Loli"), TEXT("Han llamado del juzgado: la obra, parada. Y la Cornisa ha descolgado hasta los carteles.")},
				{TEXT("Nuria"), TEXT("Entonces mañana, a por género. Que la furgoneta ya va.")},
				{TEXT("Anselmo"), TEXT("Y si no va, volamos.")}}}}},
		// --- Trabajos sueltos
		{TEXT("s_pump"), TEXT("Vuelta al pumptrack"), TEXT("Una vuelta entera sin parar. Se guarda tu mejor marca."), -1, TEXT(""), TEXT("pumptrack_salida"), 40, true, {
			{P::Monta, TEXT("Coge una bici"), TEXT("pumptrack_salida"), 3, 0, -2},
			{P::Puertas, TEXT("Da la vuelta al circuito"), TEXT("pumptrack"), 3.2f, 90, 0, 0, V::Bici}}},
		{TEXT("s_cruces"), TEXT("Bajada a las Cruces"), TEXT("De lo alto del parque al lago, en bici."), -1, TEXT(""), TEXT("cruces_alto"), 50, true, {
			{P::Monta, TEXT("Coge una bici"), TEXT("cruces_alto"), 3, 0, -2},
			{P::Puertas, TEXT("Baja hasta el lago"), TEXT("cruces"), 5, 120, 0, 0, V::Bici}}},
		{TEXT("s_pan"), TEXT("Pan del día"), TEXT("Seis barras calientes, seis bares y poco tiempo."), -1, TEXT(""), TEXT("mercado_carga"), 90, true, {
			{P::Monta, TEXT("Súbete a la furgoneta del pan"), TEXT("mercado_carga"), 3, 0, 3},
			{P::Puertas, TEXT("Reparte el pan"), TEXT("reparto"), 9, 780, 0, 0, V::Coche}}},
		{TEXT("s_taxi"), TEXT("Turno de tarde"), TEXT("Cuatro carreras en taxi por el barrio."), -1, TEXT(""), TEXT("taxi"), 110, true, {
			{P::Monta, TEXT("Coge el taxi"), TEXT("taxi"), 3, 0, 4},
			{P::Puertas, TEXT("Recoge y deja a los clientes"), TEXT("taxi"), 9, 1900, 0, 0, V::Coche}}},
		{TEXT("s_bus"), TEXT("Refuerzo de línea"), TEXT("Falta un conductor de autobús, y tú tienes dos manos."), -1, TEXT(""), TEXT("bus"), 130, true, {
			{P::Monta, TEXT("Súbete al autobús"), TEXT("bus"), 4, 0, 6},
			{P::Puertas, TEXT("Haz todas las paradas"), TEXT("bus"), 11, 1200, 0, 0, V::Coche}}},
		{TEXT("s_circuito"), TEXT("La vuelta grande"), TEXT("De Aluche a Las Águilas y vuelta, contra el reloj."), -1, TEXT(""), TEXT("circuito"), 160, true, {
			{P::Monta, TEXT("Súbete a la berlina"), TEXT("circuito"), 3, 0, 1},
			{P::Puertas, TEXT("Pasa por todas las puertas"), TEXT("circuito"), 10, 1080, 0, 0, V::Coche}}},
		{TEXT("s_lago"), TEXT("Vuelta al lago"), TEXT("Corriendo, que para eso está."), -1, TEXT(""), TEXT("lago"), 30, true, {
			{P::Puertas, TEXT("Rodea el lago a pie"), TEXT("lago"), 5, 150, 0, 0, V::APie}}},
		{TEXT("s_aros"), TEXT("Aros de Cuatro Vientos"), TEXT("Un circuito de aeródromo de libro, con la Cierzo 2."), -1, TEXT(""), TEXT("aerodromo_vuelos"), 180, true, {
			{P::Monta, TEXT("Súbete a la Cierzo 2"), TEXT("aparcamiento1"), 3, 0, -10},
			{P::Puertas, TEXT("Pasa por los aros"), TEXT("aros"), 45, 300, 0, 0, V::Avion},
			{P::Aterriza, TEXT("Aterriza"), TEXT("pista"), 420}}},
		{TEXT("s_acrobacia"), TEXT("Alcotán sobre Aluche"), TEXT("Rápido, bajo y torcido. Solo con la Alcotán."), -1, TEXT("s_aros"), TEXT("aerodromo_acro"), 260, true, {
			{P::Monta, TEXT("Súbete a la Alcotán"), TEXT("aparcamiento2"), 3, 0, -11},
			{P::Puertas, TEXT("Pasa por los aros"), TEXT("acrobacia"), 38, 240, 0, 0, V::Avion},
			{P::Aterriza, TEXT("Aterriza"), TEXT("pista"), 420}}},
	};
	return Lista;
}
