"""
pipeline_unificado_reurdido.py
Un solo clic para: Extraer de SISGO + Convertir a CSVs finales en la carpeta data/
APP-REURDIDO
"""
import os
import re
import csv
import time
import requests
from datetime import datetime, timedelta
from requests.auth import HTTPBasicAuth
from bs4 import BeautifulSoup
from collections import defaultdict
from dotenv import load_dotenv
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    print("❌ Falta pdfplumber. Instálalo con: pip install pdfplumber")
    exit(1)

# ==========================================
# 1. CONFIGURACIÓN Y FECHAS AUTOMÁTICAS
# ==========================================
load_dotenv()
USUARIO = os.getenv('USUARIO')
PASSWORD = os.getenv('PASSWORD')

if not USUARIO or not PASSWORD:
    print("❌ ERROR: Faltan credenciales. Revisa tu archivo .env")
    exit(1)

hoy = datetime.now()
ayer = hoy - timedelta(days=1)
inicio_mes = ayer.replace(day=1)

FECHA_INICIO = inicio_mes.strftime("%Y%m%d")
FECHA_FIN = ayer.strftime("%Y%m%d")

BASE_URL = "http://172.30.1.13/SISGO/produccion"
DATA_RAW = Path("data/raw")
DATA_SALIDA = Path("data")
DATA_SALIDA.mkdir(exist_ok=True)

CARPETA_RAW_ACTUAL = DATA_RAW / f"reurdido_completo_{FECHA_INICIO}_{FECHA_FIN}"
CARPETA_RAW_ACTUAL.mkdir(parents=True, exist_ok=True)

auth = HTTPBasicAuth(USUARIO, PASSWORD)
session = requests.Session()

print("="*60)
print(f"🚀 PIPELINE UNIFICADO REURDIDO")
print(f"📅 Rango automático: {FECHA_INICIO} al {FECHA_FIN}")
print(f"📁 Destino CSV finales: {DATA_SALIDA.resolve()}")
print("="*60)

# ==========================================
# 2. FUNCIONES AUXILIARES
# ==========================================
def generar_fechas(inicio, fin):
    inicio_dt = datetime.strptime(inicio, "%Y%m%d")
    fin_dt = datetime.strptime(fin, "%Y%m%d")
    fechas = []
    current = inicio_dt
    while current <= fin_dt:
        fechas.append(current.strftime("%Y%m%d"))
        current += timedelta(days=1)
    return fechas

def limpiar(s):
    return str(s).replace('\n', ' ').strip() if s is not None else ''

def normalizar_maquina(s):
    m = re.search(r'REURDIDORA\s*#\s*(\d+)', str(s), re.IGNORECASE)
    if m:
        return f"REURDIDORA # {int(m.group(1)):02d}"
    return limpiar(s)

def fecha_del_nombre(nombre):
    m = re.search(r'(\d{8})', nombre)
    return m.group(1) if m else None

# ==========================================
# 3. EXTRACCIÓN DE DATOS DE SISGO
# ==========================================
def descargar_pdf(fecha, tipo_informe):
    urls = {
        'informe_produccion': f"{BASE_URL}/reurdido_informe_produccion.php?fecha={fecha}",
        'tiempos_perdidos': f"{BASE_URL}/reurdido_informe_tiempos_perdidos.php?fecha={fecha}",
        'informe_inventario': f"{BASE_URL}/reurdido_informe_inventario.php?fecha={fecha}"
    }
    try:
        response = session.get(urls[tipo_informe], auth=auth, timeout=30)
        if response.status_code == 200 and response.content[:10].startswith(b'%PDF'):
            return response.content
    except:
        pass
    return None

def extraer_reurdido_csv(fecha):
    url = f"{BASE_URL}/reurdido.php?fecha={fecha}"
    try:
        response = session.get(url, auth=auth, timeout=30)
        response.encoding = 'windows-1252'
        if response.status_code != 200: return []
        
        soup = BeautifulSoup(response.text, 'html.parser')
        filas = soup.find_all('tr')
        datos = []
        for fila in filas:
            celdas = fila.find_all('td')
            if len(celdas) >= 17:
                numero = celdas[0].get_text(strip=True)
                if numero and numero.isdigit():
                    datos.append({
                        'fecha': fecha, 'numero': numero, 'id': celdas[1].get_text(strip=True),
                        'codigo_produccion': celdas[2].get_text(strip=True), 'inicio': celdas[3].get_text(strip=True),
                        'turno': celdas[4].get_text(strip=True), 'maquina': celdas[5].get_text(strip=True),
                        'hora_inicio': celdas[6].get_text(strip=True), 'persona': celdas[7].get_text(strip=True),
                        'estilo': celdas[8].get_text(strip=True), 'hilo': celdas[9].get_text(strip=True),
                        'madeja_lote': celdas[10].get_text(strip=True), 'lote': celdas[11].get_text(strip=True),
                        'nro_tacho': celdas[12].get_text(strip=True), 'metros_reurdir': celdas[13].get_text(strip=True),
                        'metros_producidos': celdas[14].get_text(strip=True), 'fecha_fin': celdas[15].get_text(strip=True),
                        'hora_fin': celdas[16].get_text(strip=True)
                    })
        return datos
    except Exception as e:
        print(f"   ❌ Error CSV {fecha}: {e}")
        return []

# ==========================================
# 4. CONVERSIÓN A CSVs FINALES (Lógica original)
# ==========================================
def procesar_csv_consolidado(archivo_csv_raw):
    try:
        with open(archivo_csv_raw, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            filas_por_fecha = defaultdict(list)
            for row in reader:
                fecha = row.get('fecha', '').strip()
                if fecha and len(fecha) == 8:
                    filas_por_fecha[fecha].append(row)
        
        headers_salida = ['fecha', 'maquina', 'hora_inicio', 'turno', 'persona', 'estilo', 'hilo', 'lote', 'nro_tacho', 'metros_reurdir', 'metros_producidos', 'fecha_fin', 'hora_fin']
        
        for fecha, filas in sorted(filas_por_fecha.items()):
            out = DATA_SALIDA / f"reurdido_{fecha}.csv"
            with open(out, 'w', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f)
                w.writerow(headers_salida)
                for r in filas:
                    w.writerow([
                        r.get('fecha', ''), normalizar_maquina(r.get('maquina', '')), r.get('hora_inicio', ''),
                        r.get('turno', ''), r.get('persona', ''), r.get('estilo', ''), r.get('hilo', ''),
                        r.get('lote', ''), r.get('nro_tacho', ''), r.get('metros_reurdir', ''),
                        r.get('metros_producidos', ''), r.get('fecha_fin', ''), r.get('hora_fin', '')
                    ])
            print(f"  ✅ reurdido_{fecha}.csv ({len(filas)} filas)")
    except Exception as e:
        print(f"  ❌ Error procesando CSV consolidado: {e}")

def extraer_texto_pdf(pdf_path):
    partes = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for p in pdf.pages:
            t = p.extract_text() or ''
            partes.append(t)
    return '\n'.join(partes)

def limpiar_ruido(texto):
    lineas_limpias = []
    for linea in texto.split('\n'):
        sin_nums = re.sub(r'[\s1]+', '', linea)
        if len(sin_nums) >= 3:
            lineas_limpias.append(linea)
    return '\n'.join(lineas_limpias)

def parsear_bloque_roturas(texto_bloque):
    resultados = []
    patron = re.compile(r'(?:(?<=\s)|^)(\d{1,2})\s+([A-Za-zÁÉÍÓÚÑáéíóúñ][A-Za-zÁÉÍÓÚÑáéíóúñ\s.\-()/]+?)\s+(\d{1,4})(?=\s|$|(?:\d{1,2}\s+[A-Za-z]))')
    for m in patron.finditer(texto_bloque):
        codigo, causa, cantidad = m.group(1), m.group(2).strip(), int(m.group(3))
        if len(causa) >= 3 and causa.lower() not in ['item', 'codigo', 'cantidad', 'paro', 'roturas']:
            resultados.append({'codigo': codigo, 'causa': causa, 'cantidad': cantidad})
    return resultados

def extraer_roturas_de_pdf(texto_completo):
    roturas = []
    idx_inicio = texto_completo.lower().find('roturas por maquina')
    if idx_inicio < 0: return roturas
    
    texto_seccion = texto_completo[idx_inicio:]
    partes = re.split(r'(REURDIDORA\s*#\s*\d+)', texto_seccion, flags=re.IGNORECASE)
    
    for i in range(1, len(partes), 2):
        maquina = normalizar_maquina(partes[i])
        contenido = partes[i+1] if i+1 < len(partes) else ''
        
        m_paro = re.search(r'Paro sin Roturas', contenido, re.IGNORECASE)
        bloque_roturas = contenido[:m_paro.start()] if m_paro else contenido
        bloque_paros = contenido[m_paro.end():] if m_paro else ''
        
        for r in parsear_bloque_roturas(bloque_roturas):
            roturas.append({'maquina': maquina, 'tipo': r['causa'], 'cantidad': r['cantidad'], 'categoria': 'rotura'})
        for r in parsear_bloque_roturas(bloque_paros):
            roturas.append({'maquina': maquina, 'tipo': r['causa'], 'cantidad': r['cantidad'], 'categoria': 'paro'})
    return roturas

def procesar_pdfs_produccion():
    carpeta_prod = CARPETA_RAW_ACTUAL / "pdfs_informe_produccion"
    for pdf in sorted(carpeta_prod.glob('informe_produccion_*.pdf')):
        fecha = fecha_del_nombre(pdf.name)
        if not fecha: continue
        try:
            texto = limpiar_ruido(extraer_texto_pdf(pdf))
            roturas = extraer_roturas_de_pdf(texto)
            out = DATA_SALIDA / f"roturas_{fecha}.csv"
            with open(out, 'w', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f)
                w.writerow(['fecha', 'maquina', 'tipo_rotura', 'cantidad', 'categoria'])
                for r in roturas:
                    w.writerow([fecha, r['maquina'], r['tipo'], r['cantidad'], r['categoria']])
            print(f"  ✅ roturas_{fecha}.csv ({len(roturas)} filas)")
        except Exception as e:
            print(f"  ❌ Error en {pdf.name}: {e}")

def extraer_tiempos_de_pdf(texto_completo):
    tiempos = []
    partes = re.split(r'(REURDIDORA\s*#\s*\d+)', texto_completo, flags=re.IGNORECASE)
    for i in range(1, len(partes), 2):
        maquina = normalizar_maquina(partes[i])
        contenido = partes[i+1] if i+1 < len(partes) else ''
        m_resumen = re.search(r'Resumen\s+por', contenido, re.IGNORECASE)
        if m_resumen: contenido = contenido[:m_resumen.start()]
        
        patron = re.compile(r'(?:(?<=\s)|^)(\d{1,3})\s+([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9\s.\-()/,]+?)\s+(\d+[.,]\d{1,3})\s+(\d+[.,]\d{1,3})(?=\s|$)')
        for m in patron.finditer(contenido):
            causa = m.group(2).strip()
            if len(causa) >= 3:
                tiempos.append({'maquina': maquina, 'causa': causa, 'horas': m.group(3).replace(',', '.'), 'porcentaje': m.group(4).replace(',', '.')})
    return tiempos

def procesar_pdfs_tiempos():
    carpeta_tiempos = CARPETA_RAW_ACTUAL / "pdfs_tiempos_perdidos"
    for pdf in sorted(carpeta_tiempos.glob('tiempos_perdidos_*.pdf')):
        fecha = fecha_del_nombre(pdf.name)
        if not fecha: continue
        try:
            texto = limpiar_ruido(extraer_texto_pdf(pdf))
            tiempos = extraer_tiempos_de_pdf(texto)
            out = DATA_SALIDA / f"tiempos_perdidos_{fecha}.csv"
            with open(out, 'w', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f)
                w.writerow(['fecha', 'maquina', 'causa', 'horas', 'porcentaje'])
                for t in tiempos:
                    w.writerow([fecha, t['maquina'], t['causa'], t['horas'], t['porcentaje']])
            print(f"  ✅ tiempos_perdidos_{fecha}.csv ({len(tiempos)} filas)")
        except Exception as e:
            print(f"  ❌ Error en {pdf.name}: {e}")

# ==========================================
# 5. EJECUCIÓN DEL PIPELINE
# ==========================================
def main():
    print("\n📥 PASO 1: Descargando datos de SISGO...")
    fechas = generar_fechas(FECHA_INICIO, FECHA_FIN)
    
    print("  • Descargando CSV crudo consolidado...")
    todos_datos = []
    for fecha in fechas:
        datos = extraer_reurdido_csv(fecha)
        todos_datos.extend(datos)
        time.sleep(0.3)
    
    csv_raw_path = CARPETA_RAW_ACTUAL / f'reurdido_{FECHA_INICIO}_{FECHA_FIN}.csv'
    if todos_datos:
        fieldnames = ['fecha'] + [col for col in todos_datos[0].keys() if col != 'fecha']
        with open(csv_raw_path, 'w', newline='', encoding='utf-8-sig') as archivo:
            writer = csv.DictWriter(archivo, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(todos_datos)
        print(f"  ✅ CSV crudo guardado en: {csv_raw_path}")

    print("  • Descargando PDFs...")
    informes = ['informe_produccion', 'tiempos_perdidos', 'informe_inventario']
    for tipo in informes:
        carpeta_pdf = CARPETA_RAW_ACTUAL / f"pdfs_{tipo}"
        carpeta_pdf.mkdir(exist_ok=True)
        for fecha in fechas:
            pdf_data = descargar_pdf(fecha, tipo)
            if pdf_data:
                with open(carpeta_pdf / f'{tipo}_{fecha}.pdf', 'wb') as f:
                    f.write(pdf_data)
            time.sleep(0.3)
    print("  ✅ Descarga de PDFs completada.")

    print("\n⚙️ PASO 2: Convirtiendo a CSVs finales...")
    procesar_csv_consolidado(csv_raw_path)
    procesar_pdfs_produccion()
    procesar_pdfs_tiempos()

    print("\n" + "="*60)
    # ==========================================
    # GENERAR MANIFEST (NUEVO)
    # ==========================================
    print("\n" + "="*60)
    print("📝 Generando manifest.json...")
    print("="*60)

    import json
    manifest_path = DATA_SALIDA / "manifest.json"

    CLAVES_MAESTRAS = {
        "comentarios": "comentarios.csv",
        "config": "config.csv",
    }

    manifest = None
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception as e:
            print(f"  ⚠️ No se pudo leer manifest existente: {e}")

    if manifest is None:
        manifest = {"reurdido": [], "roturas": [], "tiempos_perdidos": []}

    for clave, valor_default in CLAVES_MAESTRAS.items():
        if clave not in manifest or not manifest[clave]:
            manifest[clave] = valor_default
            print(f"  📝 {clave} restaurado a {valor_default}")

    for categoria, patron in [
        ("reurdido", "reurdido_*.csv"),
        ("roturas", "roturas_*.csv"),
        ("tiempos_perdidos", "tiempos_perdidos_*.csv"),
    ]:
        if categoria not in manifest:
            manifest[categoria] = []
        for csv_file in sorted(DATA_SALIDA.glob(patron)):
            nombre = csv_file.name
            if nombre not in manifest[categoria]:
                manifest[categoria].append(nombre)
                print(f"  📝 Agregado a {categoria}: {nombre}")

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"  ✅ manifest.json guardado")

    print("✨ ¡PROCESO COMPLETADO CON ÉXITO!")
    print(f"📁 Los archivos CSV finales están listos en: {DATA_SALIDA.resolve()}")
    print("="*60)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Proceso interrumpido por el usuario.")
    except Exception as e:
        print(f"\n\n❌ ERROR CRÍTICO: {e}")