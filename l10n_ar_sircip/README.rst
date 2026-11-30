===========================================
SIRCIP — Percepciones Convenio Multilateral
===========================================

.. warning::

   **Módulo exclusivo para Agentes de Percepción del SIRCIP.**

   Este módulo es solo para empresas que actúan como **Agentes de Percepción del SIRCIP**
   (Sistema de Recaudación del Control sobre Ingresos Brutos de Convenio Multilateral).
   No debe instalarse en empresas que no sean agentes de percepción de este régimen.

SIRCIP es el mecanismo de **ARCA** (ex AFIP) para la recaudación de percepciones de Ingresos
Brutos bajo el régimen de **Convenio Multilateral**. Es el equivalente al SIPRIB para empresas CM.

Esta es la **adaptación a Odoo 17** del módulo ``l10n_ar_sircip`` de ADHOC para Odoo 18. Ver *Diferencias con
Odoo 18*.

Instalación
===========

#. Instalar este módulo ``l10n_ar_sircip`` (depende de ``l10n_ar_account_tax_settlement``).
#. Instalar no configura ninguna compañía: cada agente se activa desde Ajustes (ver Configuración). Solo con
   datos de demostración la compañía RI demo queda como agente, con el padrón de prueba del mes anterior y del
   actual.
#. Al activar una compañía como agente, el módulo le crea:

   * Grupo de impuestos **SIRCIP**, con el código de tributo AFIP de percepción IIBB (``07``).
   * Cuenta **Percepción IIBB SIRCIP aplicada**, junto a las percepciones provinciales del plan de cuentas. Si
     el plan no trae esa cuenta (monotributo, planes personalizados), se elige en Ajustes.
   * Tres impuestos de venta con cálculo **Percepción SIRCIP**, uno por tipo de registro de la DDJJ:
     ``Percepción SIRCIP`` (1), ``Percepción SIRCIP por no inscripto`` 2% (4) y
     ``Percepción SIRCIP por falta de alta`` 1% (5).
   * Posición fiscal **Percepción - SIRCIP** (auto-detectable, secuencia 9999), que mapea cada IVA de ventas a
     sí mismo más los tres impuestos SIRCIP.
   * Los impuestos SIRCIP en cada posición fiscal que ya tenga percepciones de IIBB: una factura toma una sola
     posición fiscal.
   * Diario de liquidación **Liquidación SIRCIP Aplicado**, con la etiqueta ``Perc IIBB SIRCIP Aplicada``.

Configuración
=============

Compañías agentes de percepción
-------------------------------

#. En ``Contabilidad → Configuración → Ajustes → Localización argentina``, marcar **Agente de percepción
   SIRCIP**. Si el plan de cuentas no trae la cuenta de percepciones IIBB aplicadas, elegir la **Cuenta de
   percepción SIRCIP**; si no, se crea sola. Guardar.
#. Elegir las **Provincias adheridas a SIRCIP** en el mismo bloque de Ajustes.
#. Cargar el padrón del mes (ver *Carga del Padrón*).
#. Revisar las posiciones fiscales: el formulario avisa si a alguna le faltan los impuestos SIRCIP, si tiene
   percepciones de provincias adheridas, o si no se va a aplicar por el orden de secuencias.

En las compañías agentes, toda posición fiscal con percepciones de IIBB que se crea o se edita después recibe sola
los impuestos SIRCIP; guardar de nuevo los Ajustes tampoco duplica nada.

Provincias adheridas
--------------------

El módulo se instala **sin provincias marcadas**. La entrada en vigencia de SIRCIP es el **01/12/2026**
(Disposición de Presidencia 7/2026 de la Comisión Arbitral). A medida que cada jurisdicción lo implementa, sumarla
en **Provincias adheridas a SIRCIP** (Ajustes) o marcar **Adherida a SIRCIP** (``l10n_ar_is_sircip``) en
``Contactos → Configuración → Provincias``.

.. warning::

   Sin provincias marcadas, a un cliente **fuera del padrón** no se le aplica ninguna percepción SIRCIP, ni
   siquiera el 2% *no inscripto*. Ajustes lo avisa mientras no haya ninguna marcada.

**Fuente oficial de adhesiones:** `Spreadsheet de provincias SIRCIP <https://docs.google.com/spreadsheets/d/1yqf8C6ztxJZsmEQRC4-g2RttgMoJCqMi-Y-0_1mlugE/edit?gid=0#gid=0>`_

Código de jurisdicción de las provincias
----------------------------------------

Odoo 17 solo guarda el código de jurisdicción (901 a 924) en las etiquetas de impuestos. Este módulo lo carga también
en la provincia (``l10n_ar_jurisdiction_code``), porque lo necesita para leer el campo 7 del padrón y para el campo 7
de la DDJJ. Se ve y edita en ``Contactos → Configuración → Provincias``.

Posiciones fiscales y provincias no adheridas
---------------------------------------------

Cuando una provincia pasa a SIRCIP, sacar de las posiciones fiscales el impuesto de percepción de esa provincia (el
formulario de la posición fiscal lo avisa). Los impuestos de las provincias **no adheridas** se mantienen.

**Percepción - SIRCIP** tiene que quedar **última**. Una posición fiscal para todo el país (sin provincias ni códigos
postales) y con la misma responsabilidad AFIP empata con ella, y en un empate Odoo elige la de secuencia más baja: si
queda después, nunca se aplica. Las dos posiciones fiscales lo avisan en el formulario; se arregla bajándole la
secuencia a la otra.

Uso
===

Carga del Padrón
----------------

#. Ir a ``Contabilidad → Configuración → AFIP → Padrón de Alícuotas por Compañía``.
#. Crear un nuevo registro con:

   * **Jurisdicción:** ``Jur: SIRCIP``
   * **Desde / Hasta:** el mes del padrón
   * **Archivo:** el TXT descargado del `Portal Federal Tributario — Descargas <https://www.ca.gob.ar/>`_, suelto o
     comprimido en ZIP (con un solo archivo adentro). RAR no se acepta: descomprimirlo antes.

El padrón es mensual: sin padrón cargado para el mes no se pueden facturar ventas con la posición fiscal SIRCIP. El
período del archivo (primera columna) tiene que ser el mes de **Desde**: la Comisión Arbitral publica el del mes
siguiente el día 22, y cargarlo en el mes equivocado da error.

**Padrón de prueba:** desde *Ajustes > Contabilidad > Localización argentina*, con la compañía marcada como agente, el
botón **Cargar padrón de prueba** carga el padrón de demostración (CUITs ficticios) para el mes anterior y el actual.
Solo se ofrece en bases con datos de demostración o con el parámetro de sistema ``l10n_ar_sircip.allow_test_padron``
en ``1`` (también ``true`` o ``yes``): nunca en una base productiva. El módulo crea el parámetro apagado (``0``) al
instalarse; se edita en *Ajustes > Técnico > Parámetros del sistema*.

**Formato del padrón (CSV separado por comas):**

.. code-block:: text

   periodo,cuit,razon_social_contri,jurisdiccion_sede,crc,alicuota_unica_letra,campo7
   202602,30100100106,MI EMPRESA SA,904,34,B,5225355222512555552512420

Tabla de alícuotas (letras A–X):

+-------+-------+-------+-------+-------+-------+
| A=0%  | E=0.2%| I=0.6%| M=1.2%| Q=1.8%| U=3.5%|
+-------+-------+-------+-------+-------+-------+
| B=0.01| F=0.3%| J=0.7%| N=1.4%| R=2%  | V=4%  |
+-------+-------+-------+-------+-------+-------+
| C=0.05| G=0.4%| K=0.8%| O=1.5%| S=2.5%| W=4.5%|
+-------+-------+-------+-------+-------+-------+
| D=0.1%| H=0.5%| L=1%  | P=1.6%| T=3%  | X=5%  |
+-------+-------+-------+-------+-------+-------+

Cálculo de percepciones en facturas
-----------------------------------

La percepción se calcula en cada factura con la **provincia de entrega** (``partner_shipping_id`` o, si no tiene,
la del cliente) y el mes de la fecha de la factura. El campo 7 del padrón se lee solo para esa provincia. Según la
planilla oficial *Aplicación Códigos* de la Comisión Arbitral:

+-------------------------------------+-------------------------------------------------------------+
| Caso                                | En la factura                                               |
+=====================================+=============================================================+
| Dígito 1, 3, 4 o 5                  | ``Percepción SIRCIP`` con la alícuota de la letra           |
+-------------------------------------+-------------------------------------------------------------+
| Dígito 2 (adherida, sin alta)       | ``Percepción SIRCIP`` y, en otra línea,                     |
|                                     | ``Percepción SIRCIP por falta de alta`` 1%                  |
+-------------------------------------+-------------------------------------------------------------+
| Letra A (0%)                        | Nada (con dígito 2, solo la sobretasa). Se declara como     |
|                                     | informativo en la DDJJ                                      |
+-------------------------------------+-------------------------------------------------------------+
| Fuera del padrón, entrega adherida  | ``Percepción SIRCIP por no inscripto`` 2%                   |
+-------------------------------------+-------------------------------------------------------------+
| Fuera del padrón, entrega no        | Nada                                                        |
| adherida                            |                                                             |
+-------------------------------------+-------------------------------------------------------------+

El padrón se consulta una vez por cliente y por mes, y queda en la pestaña **Contabilidad** del contacto
(*Alícuotas PERC-RET*), con la jurisdicción ``Jur: SIRCIP``. El **número de comprobante** guarda el CRC que usa la
DDJJ, y la letra y el campo 7 quedan en la pestaña del registro.

Los tres impuestos SIRCIP se agregan a todas las líneas de la factura, pero calculan **cero** cuando no corresponden
al cliente (por ejemplo la sobretasa sin dígito 2). Una línea de impuesto en cero no se arma sola en la factura.

Generación del TXT de DDJJ
--------------------------

#. Ir al diario **Liquidación SIRCIP Aplicado**.
#. Seleccionar las percepciones del período a liquidar.
#. Usar la acción **Descargar archivo** para generar el archivo ``SIRCIP_DDJJ_<aaaamm>.zip``, con un único
   ``SIRCIP_DDJJ_<aaaamm>.txt`` adentro, como lo pide el portal. En el diario, el tipo de liquidación es
   **TXT DDJJ SIRCIP (módulo SIRCIP)**.
#. Importar el ZIP en el menú *Declaraciones Juradas* del `Portal Federal Tributario <https://www.ca.gob.ar/sistemas/sircip>`_.
   El portal pide además tipear a mano la **cantidad de registros** y el **monto total** (suma del monto
   percibido, campo 14): la ventana de descarga los muestra en un aviso arriba del archivo.

Registros que genera (campo 5, *tipo de registro*):

* **1 Percepción**, **4 No inscripto** y **5 Sobretasa**: uno por percepción, según el impuesto.
* **Notas de crédito**: el mismo tipo de registro que la percepción que devuelven, comprobante ``102``, base y monto
  **negativos**, el CRC de la factura original y, en el campo 15, la factura original como tipo + letra + punto de
  venta + número (``001A0000203431222``). Una nota de crédito sin factura original frena la generación.
* **2 Informativo**: las facturas de los meses liquidados a clientes con letra A, sea cual sea la provincia de
  entrega. No llevan percepción: salen de cruzar las facturas del mes.

Solo entran **ventas**. Campos fijos: régimen (4) siempre ``1``, código de operación exceptuada (6) siempre ``0``, CRC
de devolución (16) vacío, ABM (17) siempre ``A``, jurisdicción (7) la de entrega, punto de venta (10) y número (11)
sin ceros a la izquierda, y monto (14) igual a base × alícuota / 100 redondeado a 2 decimales.

Percepciones sufridas
---------------------

Cuando un proveedor agente de SIRCIP nos percibe, la percepción se carga en la factura de proveedor con un impuesto
de compras común (por ejemplo ``Percepción IIBB … sufrida``). No va en el TXT de SIFERE: según la Comisión Arbitral,
una vez que el agente presenta su DDJJ, SIFERE Web carga solo las percepciones SIRCIP en las deducciones del
percibido.

Diferencias con Odoo 18
=======================

La localización de Odoo 17 de este cliente no tiene el módulo ``l10n_ar_tax`` de Odoo 18 (líneas de percepción en la
posición fiscal, ``l10n_ar.partner.tax``, ``res.country.state.jurisdiction_code``). El módulo se adaptó a lo que sí
existe en v17:

+-----------------------------------------+---------------------------------------------------------------------+
| Odoo 18                                 | Odoo 17 (este módulo)                                               |
+=========================================+=====================================================================+
| Línea de percepción de la posición      | Mapeo de impuestos de la posición fiscal (IVA → IVA + SIRCIP)       |
| fiscal con webservice *Padrón*          |                                                                     |
+-----------------------------------------+---------------------------------------------------------------------+
| Un impuesto por alícuota y provincia,   | Tres impuestos por compañía con cálculo ``sircip`` que leen el      |
| copiados al facturar                    | padrón; el nombre del impuesto no lleva la alícuota ni la provincia |
+-----------------------------------------+---------------------------------------------------------------------+
| Provincia ficticia ``SIRCIP``           | Etiqueta de jurisdicción ``Jur: SIRCIP`` (código 925)               |
+-----------------------------------------+---------------------------------------------------------------------+
| ``l10n_ar.partner.tax``                 | ``res.partner.arba_alicuot``                                        |
+-----------------------------------------+---------------------------------------------------------------------+
| ``res.country.state.jurisdiction_code`` | ``res.country.state.l10n_ar_jurisdiction_code`` (de este módulo)    |
+-----------------------------------------+---------------------------------------------------------------------+
| TXT como ZIP en el wizard de descarga   | El wizard se extiende para aceptar contenido binario y un aviso     |
+-----------------------------------------+---------------------------------------------------------------------+

**No se portó** el control del dígito 4 (provincia no adherida que percibe también): no se frena la factura ni se
pide confirmación cuando falta la percepción de esa provincia, ni existe el botón *Buscar/Crear posición fiscal*,
porque dependían de los hooks de validación de ``l10n_ar_tax``. La percepción propia de la provincia no adherida se
sigue calculando con el impuesto de su jurisdicción en la posición fiscal, como cualquier otra percepción de v17.

**Compatibilidad:** pensado para cualquier base v17 con los módulos de localización de ADHOC
(``l10n_ar_account_tax_settlement`` y ``l10n_ar_account_withholding``), sin depender de ningún módulo propio de un
cliente. Probado con las versiones de ADHOC de la rama 17.0 de la que partió el cliente de desarrollo.

Referencias Oficiales
=====================

* `Diseño de Registros SIRCIP (PDF oficial) <https://www.ca.gob.ar/descargas/sircip/registros/Diseno_de_Registros_del_Sistema_SIRCIP.pdf>`_
* `Provincias adheridas al SIRCIP <https://docs.google.com/spreadsheets/d/1yqf8C6ztxJZsmEQRC4-g2RttgMoJCqMi-Y-0_1mlugE/edit?gid=0#gid=0>`_
* `Portal Federal Tributario SIRCIP <https://www.ca.gob.ar/sistemas/sircip>`_

Créditos
========

* ADHOC SA (módulo original para Odoo 18)
* Origami Software (adaptación a Odoo 17)

Contribuidores
--------------

* ADHOC SA: módulo original.
* Origami Software: adaptación y mantenimiento de las versiones 17.0, 18.0 y 19.0 en este repositorio.

Licencia
--------

Este módulo es software libre bajo la licencia `LGPL-3 <https://www.gnu.org/licenses/lgpl-3.0.html>`_.
Conserva el aviso de copyright de ADHOC SA, autor original; las modificaciones son de Origami Software y se
publican bajo la misma licencia.

Créditos
--------

.. image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar
   :height: 60px

.. image:: https://raw.githubusercontent.com/fsuleorigami/sircip/17.0/docs/origami-logo.png
   :alt: Origami Software
   :target: https://github.com/fsuleorigami
   :height: 60px
