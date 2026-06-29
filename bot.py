import discord
from discord.ext import commands
import random
import json
import os
from flask import Flask
from threading import Thread
import asyncio

app = Flask('')

@app.route('/')
def home():
    return "¡Bot encendido y corriendo 24/7!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix=";", intents=intents, help_command=None)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "progreso_rpg.json")

STATS_CLASE = {
    "Tirador":      {"atk": 15, "def": 5,  "spd": 12, "sop": 8},
    "Luchador":     {"atk": 14, "def": 8,  "spd": 10, "sop": 8},
    "Tanque":       {"atk": 7,  "def": 18, "spd": 5,  "sop": 10},
    "Soporte":      {"atk": 6,  "def": 8,  "spd": 10, "sop": 16},
    "Personalizado": None,
}
TOTAL_PUNTOS = 40
NIVELES_HABILIDADES = {2: 5, 3: 10, 4: 15}
AFK_TIMEOUT = 90

EFECTOS_ARMAS = {
    "Arma Default":  {"tipo": "ninguno",    "valor": 0,    "desc": "Sin bonificación."},
    "Espada":        {"tipo": "daño_bonus",  "valor": 0.25, "desc": "+25% daño en ataque normal."},
    "Escudo":        {"tipo": "bloqueo",     "valor": 0.60, "desc": "Bloquea 60% del daño recibido."},
    "Pistola":       {"tipo": "penetracion", "valor": 0.30, "desc": "Ignora 30% de la DEF rival."},
    "Arco":          {"tipo": "iniciativa",  "valor": 0.20, "desc": "+20% daño y prioridad de turno."},
    "Hacha":         {"tipo": "daño_bonus",  "valor": 0.35, "desc": "+35% daño pero -10% DEF propia."},
    "Varita Mágica": {"tipo": "daño_bonus",  "valor": 0.20, "desc": "+20% daño y +10% SOP."},
}

def tirar_dado_ataque():
    dado = random.randint(1, 10)
    es_critico = (dado == 10)
    daño_base = dado * 2
    if es_critico:
        daño_base = int(daño_base * 2.0)
    dado_txt = f"`[{dado}]`"
    if es_critico:
        texto = f"🎲 {dado_txt} ✨ **¡CRÍTICO x2!** → **{daño_base} dmg base**"
    else:
        texto = f"🎲 {dado_txt} → **{daño_base} dmg base**"
    return dado, es_critico, daño_base, texto

def cargar_datos():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {
                    "personajes": {str(k): v for k, v in data.get("personajes", {}).items()},
                    "tienda": data.get("tienda", {}),
                }
        except Exception as e:
            print(f"⚠️ Error al leer JSON: {e}")
    tienda_default = {}
    for nombre, ef in EFECTOS_ARMAS.items():
        tienda_default[nombre] = {"precio": 0 if nombre == "Arma Default" else 150, "desc": ef["desc"], "slot": "arma"}
    return {"personajes": {}, "tienda": tienda_default}

def guardar_datos():
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(rpg_data, f, ensure_ascii=False, indent=4)
    except Exception as e:
        print(f"⚠️ Error al guardar: {e}")

rpg_data = cargar_datos()
personajes = rpg_data["personajes"]
tienda = rpg_data["tienda"]
canales_en_combate = set()

def guardar_data_completa():
    rpg_data["personajes"] = personajes
    rpg_data["tienda"] = tienda
    guardar_datos()

def get_pj(uid, nombre):
    return next((p for p in personajes.get(str(uid), []) if p["nombre"].lower() == nombre.lower()), None)

def asegurar_economia_pj(pj):
    if "monedas" not in pj: pj["monedas"] = 100
    if "arma_equipada" not in pj: pj["arma_equipada"] = "Arma Default"
    if "inventario" not in pj: pj["inventario"] = []
    if "foto_url" not in pj: pj["foto_url"] = ""

@bot.event
async def on_ready():
    print(f"🌟 FightBot RPG Activo como {bot.user}")

# ==========================================
# MENÚ PRINCIPAL
# ==========================================
class MainMenu(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=120)
        self.ctx = ctx
    async def interaction_check(self, i): return i.user.id == self.ctx.author.id

    @discord.ui.button(label="👤 Personaje", style=discord.ButtonStyle.primary)
    async def btn_pj(self, i, b):
        e = discord.Embed(title="👤 PERSONAJE", color=discord.Color.purple())
        e.add_field(name="`;character [Nombre]`", value="Crea un personaje paso a paso.", inline=False)
        e.add_field(name="`;list`", value="Lista tus personajes con navegación.", inline=False)
        e.add_field(name="`;stats [Nombre]`", value="Ficha completa + editar habilidades.", inline=False)
        e.add_field(name="`;subirstat [Nombre]`", value="Gasta PB para subir estadísticas.", inline=False)
        e.add_field(name="`;editpj [Nombre]`", value="Editar nombre, elemento, clase o foto.", inline=False)
        e.add_field(name="`;delpj [Nombre]`", value="Eliminar un personaje.", inline=False)
        e.add_field(name="`;learn [Nombre] [Slot 2/3/4]`", value="Aprende una habilidad especial.", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)

    @discord.ui.button(label="⚔️ Pelea", style=discord.ButtonStyle.danger)
    async def btn_fight(self, i, b):
        e = discord.Embed(title="⚔️ COMBATE", color=discord.Color.red())
        e.add_field(name="`;fight @rival1 [@rival2...]`", value="Modos: 1v1, 1v1v1, 2v2 o Pelea a Muerte.\nElige tu personaje antes de entrar.", inline=False)
        e.add_field(name="`;boss [N]`", value="Sala de espera para raid cooperativo por turnos.", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)

    @discord.ui.button(label="💰 Economía", style=discord.ButtonStyle.success)
    async def btn_eco(self, i, b):
        e = discord.Embed(title="💰 ECONOMÍA", color=discord.Color.gold())
        e.add_field(name="`;eco [Personaje]`", value="Banco y tienda del personaje.", inline=False)
        e.add_field(name="`;additem [Precio] [Slot] [Nombre] - [Desc]`", value="Agrega un objeto a la tienda.", inline=False)
        e.add_field(name="`;edititem [Nombre]`", value="Edita precio, slot o descripción.", inline=False)
        e.add_field(name="`;delitem [Nombre]`", value="Elimina un ítem de la tienda.", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)

    @discord.ui.button(label="❓ Ayuda", style=discord.ButtonStyle.secondary)
    async def btn_ayuda(self, i, b): await _enviar_ayuda(i)

@bot.command()
async def menu(ctx):
    e = discord.Embed(title="🎮 FIGHTBOT RPG — MENÚ PRINCIPAL", description="Elige una sección:", color=discord.Color.blurple())
    await ctx.send(embed=e, view=MainMenu(ctx))

# ==========================================
# AYUDA
# ==========================================
async def _enviar_ayuda(interaction: discord.Interaction):
    e = discord.Embed(title="📖 MANUAL COMPLETO", color=discord.Color.blue())
    e.add_field(name="🧭 NAVEGACIÓN", value="`;menu` — Menú principal.", inline=False)
    e.add_field(name="👤 PERSONAJES", value=(
        "`;character [Nombre]` — Crea personaje paso a paso.\n"
        "`;list` — Lista tus personajes con navegación (◀▶).\n"
        "`;stats [Nombre]` — Ficha completa + botones de editar habilidades.\n"
        "`;subirstat [Nombre]` — Gasta PB para subir ATK/DEF/SPD/SOP.\n"
        "`;learn [Nombre] [2/3/4]` — Aprende habilidad (Nv5/10/15).\n"
        "`;editpj [Nombre]` — Edita nombre, elemento, clase o foto.\n"
        "`;delpj [Nombre]` — Elimina un personaje permanentemente."
    ), inline=False)
    e.add_field(name="⚔️ COMBATE", value=(
        "`;fight @rival...` — Modos: 1v1 / 1v1v1 / 2v2 / Pelea a Muerte.\n"
        "• Si tienes varios personajes, el bot te pregunta cuál usar.\n"
        "• Ataque normal: tira 1d10. Si sale 10 = CRÍTICO x2.\n"
        "• Pelea a Muerte: el perdedor queda INUTILIZABLE.\n"
        "• Focus: atacar al mismo objetivo baja el daño 10% por turno.\n"
        "• AFK: si no actúas en 90s quedas eliminado.\n"
        "• Ganar: +50 monedas, +30 XP, +2 PB al personaje.\n"
        "`;boss [N]` — Sala de espera para raid. El MVP recibe +80 XP."
    ), inline=False)
    e.add_field(name="💰 ECONOMÍA", value=(
        "`;eco [Personaje]` — Banco y tienda del personaje.\n"
        "`;additem [Precio] [Slot] [Nombre] - [Desc]` — Crea ítem.\n"
        "`;edititem [Nombre]` — Edita un ítem existente.\n"
        "`;delitem [Nombre]` — Elimina un ítem de la tienda."
    ), inline=False)
    e.add_field(name="📊 CLASES", value=(
        "• Tirador: ATK 15/DEF 5/SPD 12/SOP 8\n"
        "• Luchador: ATK 14/DEF 8/SPD 10/SOP 8\n"
        "• Tanque: ATK 7/DEF 18/SPD 5/SOP 10\n"
        "• Soporte: ATK 6/DEF 8/SPD 10/SOP 16\n"
        "• Personalizado: 40 puntos libres."
    ), inline=False)
    e.add_field(name="🗡️ ARMAS", value=(
        "• Espada: +25% daño.\n• Escudo: Bloquea 60% daño recibido.\n"
        "• Pistola: Ignora 30% DEF rival.\n• Arco: +20% daño y prioridad de turno.\n"
        "• Hacha: +35% daño, -10% DEF propia.\n• Varita Mágica: +20% daño, +10% SOP."
    ), inline=False)
    await interaction.response.send_message(embed=e, ephemeral=True)

@bot.command()
async def help(ctx):
    class V(discord.ui.View):
        @discord.ui.button(label="Ver Ayuda", style=discord.ButtonStyle.primary)
        async def b(self, i, _): await _enviar_ayuda(i)
    await ctx.send("📖 Pulsa para ver el manual:", view=V())

# ==========================================
# CREADOR DE PERSONAJES
# ==========================================
class PasoElemento(discord.ui.View):
    def __init__(self, ctx, nombre):
        super().__init__(timeout=120)
        self.ctx = ctx; self.nombre = nombre
        self.add_item(ElementoSelect(self))
    async def interaction_check(self, i): return i.user.id == self.ctx.author.id

class ElementoSelect(discord.ui.Select):
    def __init__(self, wiz):
        self.wiz = wiz
        super().__init__(placeholder="Elige el Elemento...", options=[
            discord.SelectOption(label="Fuego",     emoji="🔥"),
            discord.SelectOption(label="Agua",      emoji="💧"),
            discord.SelectOption(label="Tierra",    emoji="🌱"),
            discord.SelectOption(label="Aire",      emoji="💨"),
            discord.SelectOption(label="Luz",       emoji="✨"),
            discord.SelectOption(label="Oscuridad", emoji="🌙"),
        ])
    async def callback(self, i):
        self.wiz.stop(); await i.response.defer()
        await self.wiz.ctx.send(f"✅ Elemento **{self.values[0]}** elegido.\n**Paso 2/4** — Elige la Clase:", view=PasoClase(self.wiz.ctx, self.wiz.nombre, self.values[0]))

class PasoClase(discord.ui.View):
    def __init__(self, ctx, nombre, elemento):
        super().__init__(timeout=120)
        self.ctx = ctx; self.nombre = nombre; self.elemento = elemento
        self.add_item(ClaseSelect(self))
    async def interaction_check(self, i): return i.user.id == self.ctx.author.id

class ClaseSelect(discord.ui.Select):
    def __init__(self, wiz):
        self.wiz = wiz
        super().__init__(placeholder="Elige la Clase...", options=[
            discord.SelectOption(label="Tirador",      emoji="🏹", description="ATK alto, SPD alto"),
            discord.SelectOption(label="Luchador",     emoji="⚔️", description="ATK alto, equilibrado"),
            discord.SelectOption(label="Tanque",       emoji="🛡️", description="DEF muy alta"),
            discord.SelectOption(label="Soporte",      emoji="🧪", description="SOP muy alto"),
            discord.SelectOption(label="Personalizado",emoji="👑", description="Distribuye 40 puntos"),
        ])
    async def callback(self, i):
        self.wiz.stop(); clase = self.values[0]; await i.response.defer()
        if clase == "Personalizado":
            await self.wiz.ctx.send("✅ Clase **Personalizado**.\n**Paso 3/4** — Distribuye tus **40 puntos**:", view=PasoPersonalizado(self.wiz.ctx, self.wiz.nombre, self.wiz.elemento))
        else:
            stats = STATS_CLASE[clase].copy()
            await self.wiz.ctx.send(f"✅ Clase **{clase}**.\n**Paso 3/4** — Configura tu Habilidad Inicial:", view=PasoHabilidad(self.wiz.ctx, self.wiz.nombre, self.wiz.elemento, clase, stats))

class PasoPersonalizado(discord.ui.View):
    def __init__(self, ctx, nombre, elemento):
        super().__init__(timeout=180)
        self.ctx = ctx; self.nombre = nombre; self.elemento = elemento
        self.stats = {"atk": 1, "def": 1, "spd": 1, "sop": 1}
        self.pts = TOTAL_PUNTOS - 4; self._refresh()
    async def interaction_check(self, i): return i.user.id == self.ctx.author.id
    def _refresh(self):
        self.clear_items()
        for stat in ["atk","def","spd","sop"]:
            b = discord.ui.Button(label=f"+{stat.upper()} ({self.stats[stat]})", style=discord.ButtonStyle.secondary)
            b.callback = self._make(stat); self.add_item(b)
        c = discord.ui.Button(label=f"✅ Confirmar ({self.pts} pts restantes)", style=discord.ButtonStyle.success if self.pts==0 else discord.ButtonStyle.secondary, row=1)
        c.callback = self._confirmar; self.add_item(c)
    def _make(self, stat):
        async def cb(i):
            if self.pts<=0: return await i.response.send_message("❌ Sin puntos.", ephemeral=True)
            self.stats[stat]+=1; self.pts-=1; self._refresh()
            await i.response.edit_message(content=f"**Puntos restantes: {self.pts}**\nATK:{self.stats['atk']} DEF:{self.stats['def']} SPD:{self.stats['spd']} SOP:{self.stats['sop']}", view=self)
        return cb
    async def _confirmar(self, i):
        if self.pts>0: return await i.response.send_message(f"❌ Aún tienes {self.pts} puntos sin asignar.", ephemeral=True)
        self.stop(); await i.response.defer()
        await self.ctx.send("**Paso 4/4** — Configura tu Habilidad Inicial:", view=PasoHabilidad(self.ctx, self.nombre, self.elemento, "Personalizado", self.stats.copy()))

class PasoHabilidad(discord.ui.View):
    def __init__(self, ctx, nombre, elemento, clase, stats):
        super().__init__(timeout=180)
        self.ctx=ctx; self.nombre=nombre; self.elemento=elemento; self.clase=clase; self.stats=stats
        self.tipo=None; self.valor_tipo="dado"; self.mult="x1"; self._refresh()
    async def interaction_check(self, i): return i.user.id == self.ctx.author.id
    def _refresh(self):
        self.clear_items()
        s1=discord.ui.Select(placeholder="Tipo de efecto...", options=[
            discord.SelectOption(label="Daño",emoji="💥",value="daño"),
            discord.SelectOption(label="Recuperación",emoji="💚",value="recuperacion"),
            discord.SelectOption(label="Defensa",emoji="🛡️",value="defensa"),
        ], row=0); s1.callback=lambda i: self._set(i,"tipo",i.data["values"][0]); self.add_item(s1)
        s2=discord.ui.Select(placeholder="Valor por acierto...", options=[
            discord.SelectOption(label="Número del dado",value="dado"),
            discord.SelectOption(label="Valor fijo",value="fijo"),
        ], row=1); s2.callback=lambda i: self._set(i,"valor_tipo",i.data["values"][0]); self.add_item(s2)
        s3=discord.ui.Select(placeholder="Multiplicador crítico...", options=[
            discord.SelectOption(label="x1",value="x1"),
            discord.SelectOption(label="x1.5",value="x1.5"),
            discord.SelectOption(label="x2",value="x2"),
        ], row=2); s3.callback=lambda i: self._set(i,"mult",i.data["values"][0]); self.add_item(s3)
        b=discord.ui.Button(label="📝 Continuar",style=discord.ButtonStyle.primary,row=3); b.callback=self._continuar; self.add_item(b)
    async def _set(self, i, key, val):
        setattr(self,key,val); await i.response.send_message(f"✅ `{key}` = **{val}**", ephemeral=True)
    async def _continuar(self, i):
        if not self.tipo: return await i.response.send_message("❌ Elige tipo primero.", ephemeral=True)
        await i.response.defer(); self.stop()
        await _flujo_hab_texto(self.ctx, self.nombre, self.elemento, self.clase, self.stats, self.tipo, self.valor_tipo, self.mult, slot="1", es_nuevo=True)

async def _flujo_hab_texto(ctx, nombre_pj, elemento, clase, stats, tipo, valor_tipo, mult, slot="1", es_nuevo=False, pj=None):
    def check(m): return m.author.id==ctx.author.id and m.channel.id==ctx.channel.id
    preguntas=[
        ("📛 ¿Nombre de la habilidad?","nombre"),
        ("💰 ¿Costo en PB?","costo_pb"),
        ("🎲 ¿Cuántos dados de 10 se tiran?","dados"),
        ("🎯 ¿Desde qué número se considera acierto? (1-10)","umbral"),
        ("🔢 Valor fijo por acierto (pon 0 si usas el número del dado):","valor_fijo"),
        ("💬 Mensaje personalizado (`skip` para omitir):","mensaje"),
        ("🖼️ URL del GIF (`skip` para omitir):","url"),
    ]
    datos={}
    for pregunta,key in preguntas:
        await ctx.send(pregunta)
        try:
            r=await bot.wait_for("message",check=check,timeout=60)
            datos[key]=r.content if r.content.lower()!="skip" else ""
        except asyncio.TimeoutError: return await ctx.send("⏰ Tiempo agotado.")
    try:
        costo=int(datos["costo_pb"]) if datos["costo_pb"] else 3
        dados=int(datos["dados"]) if datos["dados"] else 2
        umbral=int(datos["umbral"]) if datos["umbral"] else 6
        valor_fijo=int(datos["valor_fijo"]) if datos["valor_fijo"] else 5
    except: return await ctx.send("❌ Valores numéricos inválidos.")
    hab={"nombre":datos["nombre"] or f"Ataque {elemento}","tipo":tipo,"costo_pb":costo,"dados":dados,"umbral":umbral,
         "valor_tipo":valor_tipo,"valor_fijo":valor_fijo,"multiplicador":mult,"mensaje":datos["mensaje"],"url":datos["url"],"desc":f"Habilidad tipo {tipo}."}
    if es_nuevo:
        uid=str(ctx.author.id)
        if uid not in personajes: personajes[uid]=[]
        nuevo_pj={"nombre":nombre_pj,"elemento":elemento,"clase":clase,"nivel":1,"xp":0,"pb_guardados":0,"stats":stats,
                  "monedas":100,"arma_equipada":"Arma Default","inventario":[],"inutilizable":False,"foto_url":"",
                  "habilidades":{"1":hab,"2":None,"3":None,"4":None}}
        personajes[uid].append(nuevo_pj); guardar_data_completa()
        e=discord.Embed(title="✅ ¡PERSONAJE CREADO!",color=discord.Color.green())
        e.add_field(name="Nombre",value=nombre_pj,inline=True)
        e.add_field(name="Elemento",value=elemento,inline=True)
        e.add_field(name="Clase",value=clase,inline=True)
        e.add_field(name="Stats",value=f"ATK:{stats['atk']} DEF:{stats['def']} SPD:{stats['spd']} SOP:{stats['sop']}",inline=False)
        e.add_field(name="Habilidad Slot 1",value=f"**{hab['nombre']}** ({tipo}) PB:{costo} Dados:{dados} Umbral:{umbral}+",inline=False)
        e.set_footer(text="Tip: usa ;editpj para agregar una foto a tu personaje.")
        await ctx.send(embed=e)
    else:
        pj["habilidades"][str(slot)]=hab; guardar_data_completa()
        e=discord.Embed(title=f"✅ Habilidad actualizada — Slot {slot}",color=discord.Color.green())
        e.add_field(name="Nombre",value=hab["nombre"],inline=True)
        e.add_field(name="Tipo",value=hab["tipo"],inline=True)
        e.add_field(name="Costo PB",value=str(costo),inline=True)
        e.add_field(name="Dados",value=str(dados),inline=True)
        e.add_field(name="Umbral",value=f"{umbral}+",inline=True)
        e.add_field(name="Crítico",value=mult,inline=True)
        if hab["url"]: e.set_image(url=hab["url"])
        await ctx.send(embed=e)

@bot.command()
async def character(ctx, *, nombre: str):
    await ctx.send(f"🎮 Creando **{nombre}**\n**Paso 1/4** — Elige el Elemento:", view=PasoElemento(ctx, nombre))

# ==========================================
# LEARN
# ==========================================
class LearnMenu(discord.ui.View):
    def __init__(self, ctx, pj, slot):
        super().__init__(timeout=120)
        self.ctx=ctx; self.pj=pj; self.slot=slot
        self.tipo=None; self.valor_tipo="dado"; self.mult="x1"; self._refresh()
    async def interaction_check(self, i): return i.user.id==self.ctx.author.id
    def _refresh(self):
        self.clear_items()
        s1=discord.ui.Select(placeholder="Tipo de efecto...", options=[
            discord.SelectOption(label="Daño",emoji="💥",value="daño"),
            discord.SelectOption(label="Recuperación",emoji="💚",value="recuperacion"),
            discord.SelectOption(label="Defensa",emoji="🛡️",value="defensa"),
        ], row=0); s1.callback=lambda i: self._set(i,"tipo",i.data["values"][0]); self.add_item(s1)
        s2=discord.ui.Select(placeholder="Valor por acierto...", options=[
            discord.SelectOption(label="Número del dado",value="dado"),
            discord.SelectOption(label="Valor fijo",value="fijo"),
        ], row=1); s2.callback=lambda i: self._set(i,"valor_tipo",i.data["values"][0]); self.add_item(s2)
        s3=discord.ui.Select(placeholder="Multiplicador crítico...", options=[
            discord.SelectOption(label="x1",value="x1"),
            discord.SelectOption(label="x1.5",value="x1.5"),
            discord.SelectOption(label="x2",value="x2"),
        ], row=2); s3.callback=lambda i: self._set(i,"mult",i.data["values"][0]); self.add_item(s3)
        b=discord.ui.Button(label="📝 Continuar",style=discord.ButtonStyle.primary,row=3); b.callback=self._continuar; self.add_item(b)
    async def _set(self, i, key, val):
        setattr(self,key,val); await i.response.send_message(f"✅ `{key}` = **{val}**", ephemeral=True)
    async def _continuar(self, i):
        if not self.tipo: return await i.response.send_message("❌ Elige tipo primero.", ephemeral=True)
        await i.response.defer(); self.stop()
        await _flujo_hab_texto(self.ctx,self.pj["nombre"],self.pj["elemento"],self.pj["clase"],self.pj["stats"],self.tipo,self.valor_tipo,self.mult,slot=str(self.slot),es_nuevo=False,pj=self.pj)

@bot.command()
async def learn(ctx, nombre_pj: str, slot: int):
    uid=str(ctx.author.id); pj=get_pj(uid,nombre_pj)
    if not pj: return await ctx.send(f"❌ Personaje `{nombre_pj}` no encontrado.")
    if slot not in [2,3,4]: return await ctx.send("❌ El slot debe ser 2, 3 o 4.")
    nv_req=NIVELES_HABILIDADES[slot]
    if pj["nivel"]<nv_req: return await ctx.send(f"❌ Necesitas **Nivel {nv_req}** para Slot {slot}. Tu nivel: {pj['nivel']}.")
    e=discord.Embed(title=f"📚 Aprendiendo — Slot {slot}",description="Selecciona opciones y luego presiona Continuar:",color=discord.Color.orange())
    await ctx.send(embed=e,view=LearnMenu(ctx,pj,slot))

# ==========================================
# EDITAR Y ELIMINAR PERSONAJE
# ==========================================
@bot.command()
async def editpj(ctx, *, nombre_pj: str):
    uid=str(ctx.author.id); pj=get_pj(uid,nombre_pj)
    if not pj: return await ctx.send(f"❌ Personaje `{nombre_pj}` no encontrado.")
    asegurar_economia_pj(pj)
    class EditPjView(discord.ui.View):
        def __init__(self2): super().__init__(timeout=120)
        async def interaction_check(self2, i): return i.user.id==ctx.author.id
        @discord.ui.button(label="✏️ Cambiar Nombre",style=discord.ButtonStyle.primary)
        async def cambiar_nombre(self2, i, b):
            await i.response.send_message("📛 Escribe el nuevo nombre:")
            def chk(m): return m.author.id==ctx.author.id and m.channel.id==ctx.channel.id
            try:
                msg=await bot.wait_for("message",check=chk,timeout=60)
                pj["nombre"]=msg.content; guardar_data_completa()
                await ctx.send(f"✅ Nombre cambiado a **{pj['nombre']}**.")
            except asyncio.TimeoutError: await ctx.send("⏰ Tiempo agotado.")
        @discord.ui.button(label="🖼️ Cambiar Foto",style=discord.ButtonStyle.primary)
        async def cambiar_foto(self2, i, b):
            await i.response.send_message("🖼️ Envía la URL de la imagen (o escribe `borrar`):")
            def chk(m): return m.author.id==ctx.author.id and m.channel.id==ctx.channel.id
            try:
                msg=await bot.wait_for("message",check=chk,timeout=60)
                if msg.content.lower()=="borrar":
                    pj["foto_url"]=""; guardar_data_completa(); await ctx.send("🗑️ Foto eliminada.")
                else:
                    pj["foto_url"]=msg.content.strip(); guardar_data_completa()
                    e2=discord.Embed(title=f"✅ Foto actualizada — {pj['nombre']}",color=discord.Color.green())
                    e2.set_thumbnail(url=pj["foto_url"]); await ctx.send(embed=e2)
            except asyncio.TimeoutError: await ctx.send("⏰ Tiempo agotado.")
        @discord.ui.button(label="🔥 Cambiar Elemento",style=discord.ButtonStyle.secondary)
        async def cambiar_elem(self2, i, b):
            class ElemView(discord.ui.View):
                async def interaction_check(self3, i2): return i2.user.id==ctx.author.id
            sel=discord.ui.Select(placeholder="Nuevo elemento...", options=[
                discord.SelectOption(label="Fuego",emoji="🔥"), discord.SelectOption(label="Agua",emoji="💧"),
                discord.SelectOption(label="Tierra",emoji="🌱"), discord.SelectOption(label="Aire",emoji="💨"),
                discord.SelectOption(label="Luz",emoji="✨"), discord.SelectOption(label="Oscuridad",emoji="🌙"),
            ])
            async def sel_cb(i2):
                pj["elemento"]=i2.data["values"][0]; guardar_data_completa()
                await i2.response.send_message(f"✅ Elemento cambiado a **{pj['elemento']}**.")
            sel.callback=sel_cb; v=ElemView(); v.add_item(sel)
            await i.response.send_message("Elige el nuevo elemento:", view=v, ephemeral=True)
        @discord.ui.button(label="⚔️ Cambiar Clase",style=discord.ButtonStyle.secondary)
        async def cambiar_clase(self2, i, b):
            class ClaseView(discord.ui.View):
                async def interaction_check(self3, i2): return i2.user.id==ctx.author.id
            sel=discord.ui.Select(placeholder="Nueva clase...", options=[
                discord.SelectOption(label="Tirador",emoji="🏹"), discord.SelectOption(label="Luchador",emoji="⚔️"),
                discord.SelectOption(label="Tanque",emoji="🛡️"), discord.SelectOption(label="Soporte",emoji="🧪"),
                discord.SelectOption(label="Personalizado",emoji="👑"),
            ])
            async def sel_cb(i2):
                nueva=i2.data["values"][0]
                pj["clase"]=nueva
                if nueva!="Personalizado": pj["stats"]=STATS_CLASE[nueva].copy()
                guardar_data_completa()
                await i2.response.send_message(f"✅ Clase cambiada a **{nueva}**.")
            sel.callback=sel_cb; v=ClaseView(); v.add_item(sel)
            await i.response.send_message("Elige la nueva clase:", view=v, ephemeral=True)
    e=discord.Embed(title=f"✏️ EDITANDO: {pj['nombre']}",color=discord.Color.orange())
    e.add_field(name="Elemento",value=pj["elemento"],inline=True)
    e.add_field(name="Clase",value=pj["clase"],inline=True)
    if pj.get("foto_url",""): e.set_thumbnail(url=pj["foto_url"])
    await ctx.send(embed=e,view=EditPjView())

@bot.command()
async def delpj(ctx, *, nombre_pj: str):
    uid=str(ctx.author.id); pj=get_pj(uid,nombre_pj)
    if not pj: return await ctx.send(f"❌ Personaje `{nombre_pj}` no encontrado.")
    class ConfirmDel(discord.ui.View):
        async def interaction_check(self, i): return i.user.id==ctx.author.id
        @discord.ui.button(label="✅ Sí, eliminar",style=discord.ButtonStyle.danger)
        async def confirmar(self, i, b):
            self.stop(); personajes[uid].remove(pj); guardar_data_completa()
            await i.response.send_message(f"🗑️ Personaje **{nombre_pj}** eliminado.")
        @discord.ui.button(label="❌ Cancelar",style=discord.ButtonStyle.secondary)
        async def cancelar(self, i, b):
            self.stop(); await i.response.send_message("❌ Cancelado.",ephemeral=True)
    await ctx.send(f"⚠️ ¿Seguro que quieres eliminar **{nombre_pj}**?",view=ConfirmDel())

# ==========================================
# STATS Y SUBIR STATS
# ==========================================
class EditHabView(discord.ui.View):
    def __init__(self, ctx, pj, slots_disponibles):
        super().__init__(timeout=120)
        self.ctx=ctx; self.pj=pj
        for slot in slots_disponibles:
            hab=pj["habilidades"].get(str(slot))
            label=f"✏️ Editar Slot {slot}: {hab['nombre']}" if hab else f"📝 Crear Slot {slot}"
            b=discord.ui.Button(label=label[:80],style=discord.ButtonStyle.secondary)
            b.callback=self._make(slot); self.add_item(b)
    async def interaction_check(self, i): return i.user.id==self.ctx.author.id
    def _make(self, slot):
        async def cb(i):
            await i.response.defer()
            await self.ctx.send(f"📚 Editando Slot {slot}. Selecciona opciones:", view=LearnMenu(self.ctx,self.pj,slot))
        return cb

@bot.command()
async def stats(ctx, *, nombre_pj: str):
    uid=str(ctx.author.id); pj=get_pj(uid,nombre_pj)
    if not pj: return await ctx.send(f"❌ Personaje `{nombre_pj}` no encontrado.")
    asegurar_economia_pj(pj)
    arma=pj.get("arma_equipada","Arma Default")
    efecto=EFECTOS_ARMAS.get(arma,EFECTOS_ARMAS["Arma Default"])
    s=pj["stats"]; estado="🔴 INUTILIZABLE" if pj.get("inutilizable") else "🟢 Activo"
    e=discord.Embed(title=f"📋 FICHA: {pj['nombre'].upper()}",color=discord.Color.red() if pj.get("inutilizable") else discord.Color.purple())
    e.add_field(name="Estado",value=estado,inline=True)
    e.add_field(name="Elemento",value=pj["elemento"],inline=True)
    e.add_field(name="Clase",value=pj["clase"],inline=True)
    e.add_field(name="Nivel",value=str(pj["nivel"]),inline=True)
    e.add_field(name="XP",value=f"{pj.get('xp',0)}/100",inline=True)
    e.add_field(name="PB Guard.",value=str(pj.get("pb_guardados",0)),inline=True)
    e.add_field(name="Stats",value=f"ATK:**{s['atk']}** DEF:**{s['def']}** SPD:**{s['spd']}** SOP:**{s['sop']}**",inline=False)
    e.add_field(name="Monedas",value=f"🪙 {pj.get('monedas',100)}",inline=True)
    e.add_field(name="Arma",value=f"🗡️ {arma} — *{efecto['desc']}*",inline=False)
    for slot in ["1","2","3","4"]:
        hab=pj["habilidades"].get(slot)
        nv_req=NIVELES_HABILIDADES.get(int(slot),1)
        if hab:
            e.add_field(name=f"Slot {slot}: {hab['nombre']}",value=f"Tipo:{hab['tipo']} PB:{hab['costo_pb']} Dados:{hab['dados']} Umbral:{hab['umbral']}+ Crit:{hab['multiplicador']}",inline=False)
        else:
            e.add_field(name=f"Slot {slot}: *(vacío)*",value=f"Desbloqueo en Nivel {nv_req}.",inline=False)
    if pj.get("foto_url",""): e.set_thumbnail(url=pj["foto_url"])
    slots_ed=[1]+[sv for sv in [2,3,4] if pj["nivel"]>=NIVELES_HABILIDADES.get(sv,1)]
    await ctx.send(embed=e,view=EditHabView(ctx,pj,slots_ed))

class SubirStatView(discord.ui.View):
    def __init__(self, ctx, pj):
        super().__init__(timeout=120)
        self.ctx=ctx; self.pj=pj; self._refresh()
    async def interaction_check(self, i): return i.user.id==self.ctx.author.id
    def _refresh(self):
        self.clear_items(); pb=self.pj.get("pb_guardados",0)
        for stat in ["atk","def","spd","sop"]:
            b=discord.ui.Button(label=f"+1 {stat.upper()} — {self.pj['stats'][stat]} (1 PB)",style=discord.ButtonStyle.primary,disabled=pb<1)
            b.callback=self._make(stat); self.add_item(b)
    def _make(self, stat):
        async def cb(i):
            if self.pj.get("pb_guardados",0)<1: return await i.response.send_message("❌ Sin PB.",ephemeral=True)
            self.pj["stats"][stat]+=1; self.pj["pb_guardados"]-=1
            guardar_data_completa(); self._refresh()
            s=self.pj["stats"]
            await i.response.edit_message(content=f"✅ **{stat.upper()}** subido a **{s[stat]}**.\nPB restantes: **{self.pj['pb_guardados']}**\nATK:{s['atk']} DEF:{s['def']} SPD:{s['spd']} SOP:{s['sop']}",view=self)
        return cb

@bot.command()
async def subirstat(ctx, *, nombre_pj: str):
    uid=str(ctx.author.id); pj=get_pj(uid,nombre_pj)
    if not pj: return await ctx.send(f"❌ Personaje `{nombre_pj}` no encontrado.")
    s=pj["stats"]
    await ctx.send(f"📊 **{pj['nombre']}** — PB disponibles: **{pj.get('pb_guardados',0)}**\nATK:{s['atk']} DEF:{s['def']} SPD:{s['spd']} SOP:{s['sop']}",view=SubirStatView(ctx,pj))

@bot.command(name="list")
async def list_pj(ctx):
    uid=str(ctx.author.id)
    if uid not in personajes or not personajes[uid]: return await ctx.send("❌ No tienes personajes.")
    lista=personajes[uid]; pagina=[0]
    def build_embed(idx):
        pj=lista[idx]; asegurar_economia_pj(pj); s=pj["stats"]
        arma=pj.get("arma_equipada","Arma Default")
        estado="🔴 INUTILIZABLE" if pj.get("inutilizable") else "🟢 Activo"
        color=discord.Color.red() if pj.get("inutilizable") else discord.Color.purple()
        e=discord.Embed(title=f"📋 {pj['nombre'].upper()}",description=f"{estado} | **{pj['elemento']}** · **{pj['clase']}**",color=color)
        e.add_field(name="Nivel",value=str(pj["nivel"]),inline=True)
        e.add_field(name="XP",value=f"{pj.get('xp',0)}/100",inline=True)
        e.add_field(name="PB",value=str(pj.get("pb_guardados",0)),inline=True)
        e.add_field(name="ATK",value=str(s["atk"]),inline=True)
        e.add_field(name="DEF",value=str(s["def"]),inline=True)
        e.add_field(name="SPD",value=str(s["spd"]),inline=True)
        e.add_field(name="SOP",value=str(s["sop"]),inline=True)
        e.add_field(name="Monedas",value=f"🪙 {pj.get('monedas',100)}",inline=True)
        e.add_field(name="Arma",value=f"🗡️ {arma}",inline=True)
        habs=[f"**[{sl}]** {h['nombre']} ({h['tipo']})" for sl in ["1","2","3","4"] if (h:=pj["habilidades"].get(sl))]
        if habs: e.add_field(name="Habilidades",value="\n".join(habs),inline=False)
        if pj.get("foto_url",""): e.set_thumbnail(url=pj["foto_url"])
        e.set_footer(text=f"Personaje {idx+1} de {len(lista)} · {ctx.author.name}")
        return e
    class ListaView(discord.ui.View):
        def __init__(self2): super().__init__(timeout=120); self2._refresh()
        async def interaction_check(self2, i): return i.user.id==ctx.author.id
        def _refresh(self2):
            self2.clear_items(); idx=pagina[0]
            prev=discord.ui.Button(label="◀",style=discord.ButtonStyle.secondary,disabled=idx==0)
            prev.callback=self2._prev; self2.add_item(prev)
            nxt=discord.ui.Button(label="▶",style=discord.ButtonStyle.secondary,disabled=idx==len(lista)-1)
            nxt.callback=self2._next; self2.add_item(nxt)
            sb=discord.ui.Button(label="📋 Ver ficha completa",style=discord.ButtonStyle.primary)
            sb.callback=self2._ver_stats; self2.add_item(sb)
            eb=discord.ui.Button(label="✏️ Editar",style=discord.ButtonStyle.secondary)
            eb.callback=self2._editar; self2.add_item(eb)
            db=discord.ui.Button(label="🗑️ Eliminar",style=discord.ButtonStyle.danger,row=1)
            db.callback=self2._eliminar; self2.add_item(db)
        async def _prev(self2, i):
            pagina[0]=max(0,pagina[0]-1); self2._refresh()
            await i.response.edit_message(embed=build_embed(pagina[0]),view=self2)
        async def _next(self2, i):
            pagina[0]=min(len(lista)-1,pagina[0]+1); self2._refresh()
            await i.response.edit_message(embed=build_embed(pagina[0]),view=self2)
        async def _ver_stats(self2, i):
            pj=lista[pagina[0]]; await i.response.defer()
            await ctx.invoke(bot.get_command("stats"),nombre_pj=pj["nombre"])
        async def _editar(self2, i):
            pj=lista[pagina[0]]; await i.response.defer()
            await ctx.invoke(bot.get_command("editpj"),nombre_pj=pj["nombre"])
        async def _eliminar(self2, i):
            pj=lista[pagina[0]]
            class ConfirmDel(discord.ui.View):
                async def interaction_check(self3, i2): return i2.user.id==ctx.author.id
                @discord.ui.button(label="✅ Sí, eliminar",style=discord.ButtonStyle.danger)
                async def confirmar(self3, i2, b):
                    self3.stop(); personajes[uid].remove(pj); guardar_data_completa()
                    await i2.response.send_message(f"🗑️ **{pj['nombre']}** eliminado.",ephemeral=True)
                    if not personajes[uid]: await i.message.edit(content="❌ No tienes más personajes.",embed=None,view=None)
                    else:
                        pagina[0]=max(0,pagina[0]-1); self2._refresh()
                        await i.message.edit(embed=build_embed(pagina[0]),view=self2)
                @discord.ui.button(label="❌ Cancelar",style=discord.ButtonStyle.secondary)
                async def cancelar(self3, i2, b):
                    self3.stop(); await i2.response.send_message("❌ Cancelado.",ephemeral=True)
            await i.response.send_message(f"⚠️ ¿Eliminar **{pj['nombre']}**?",view=ConfirmDel(),ephemeral=True)
    await ctx.send(embed=build_embed(0),view=ListaView())

# ==========================================
# SELECCIÓN DE PERSONAJE PARA COMBATE
# ==========================================
class SeleccionPJView(discord.ui.View):
    def __init__(self, jugadores, canal, callback_iniciar):
        super().__init__(timeout=60)
        self.jugadores=jugadores; self.canal=canal; self.callback_iniciar=callback_iniciar
        self.selecciones={}; self._construir()
    async def on_timeout(self):
        canales_en_combate.discard(self.canal.id)
        try: await self.canal.send("⏰ Selección de personaje expirada. Pelea cancelada.")
        except: pass
    def _construir(self):
        self.clear_items()
        for jugador in self.jugadores:
            uid=str(jugador.id)
            pjs_validos=[p for p in personajes.get(uid,[]) if not p.get("inutilizable")]
            if not pjs_validos: continue
            opts=[]
            for pj in pjs_validos[:25]:
                s=pj["stats"]
                opts.append(discord.SelectOption(label=pj["nombre"],value=pj["nombre"],description=f"Nv{pj['nivel']} {pj['clase']} | ATK:{s['atk']} DEF:{s['def']}",emoji="⚔️"))
            if opts:
                # ← FIX: usar _vista en vez de parent para evitar conflicto con discord.py
                sel=PJSelector(jugador, opts, self)
                self.add_item(sel)
    async def verificar_completo(self):
        if len(self.selecciones)==len(self.jugadores):
            self.stop(); await self.callback_iniciar(self.selecciones)

# ← FIX PRINCIPAL: renombrar parent -> _vista para evitar el error
class PJSelector(discord.ui.Select):
    def __init__(self, jugador, opciones, vista_padre):
        self.jugador=jugador
        self._vista=vista_padre          # ← antes era self.parent (conflicto con discord.py)
        super().__init__(placeholder=f"{jugador.name}: elige tu personaje...",options=opciones,min_values=1,max_values=1)
    async def callback(self, i: discord.Interaction):
        if i.user.id!=self.jugador.id: return await i.response.send_message("❌ Este selector no es tuyo.",ephemeral=True)
        uid=str(self.jugador.id); pj=get_pj(uid,self.values[0])
        if not pj: return await i.response.send_message("❌ Personaje no encontrado.",ephemeral=True)
        asegurar_economia_pj(pj)
        self._vista.selecciones[self.jugador.id]=pj
        self.disabled=True
        foto=pj.get("foto_url","")
        resp=f"✅ **{self.jugador.name}** eligió a **{pj['nombre']}**"
        if foto:
            e=discord.Embed(description=resp,color=discord.Color.green()); e.set_thumbnail(url=foto)
            await i.response.send_message(embed=e,ephemeral=True)
        else:
            await i.response.send_message(resp,ephemeral=True)
        await self._vista.verificar_completo()

# ==========================================
# ECONOMÍA POR PERSONAJE
# ==========================================
class TiendaPjSelect(discord.ui.Select):
    def __init__(self, ctx, pj):
        self.ctx=ctx; self.pj=pj
        opts=[]
        for nombre,datos in list(tienda.items())[:25]:
            emoji={"arma":"🗡️","armadura":"🛡️","consumible":"🧪"}.get(datos.get("slot","arma"),"📦")
            opts.append(discord.SelectOption(label=nombre,description=f"💰{datos['precio']} | {datos['desc'][:40]}",emoji=emoji))
        if not opts: opts=[discord.SelectOption(label="Vacío",value="vacío")]
        super().__init__(placeholder="Comprar objeto...",options=opts)
    async def callback(self, i):
        if i.user.id!=self.ctx.author.id: return await i.response.send_message("❌ No es tu tienda.",ephemeral=True)
        item=self.values[0]
        if item=="vacío": return await i.response.defer()
        precio=tienda[item]["precio"]
        if self.pj.get("monedas",0)<precio: return await i.response.send_message(f"❌ Necesitas {precio} monedas.",ephemeral=True)
        self.pj["monedas"]=self.pj.get("monedas",0)-precio
        slot=tienda[item].get("slot","arma")
        if slot=="arma": self.pj["arma_equipada"]=item
        inv=self.pj.get("inventario",[])
        if item not in inv: inv.append(item)
        self.pj["inventario"]=inv; guardar_data_completa()
        efecto=EFECTOS_ARMAS.get(item,{}).get("desc","")
        await i.response.send_message(f"✅ **{item}** comprado por {precio} monedas.\n"+(f"🗡️ Equipado. *{efecto}*" if slot=="arma" else "📦 En inventario."))

class EcoView(discord.ui.View):
    def __init__(self, ctx, pj): super().__init__(timeout=120); self.add_item(TiendaPjSelect(ctx,pj))

@bot.command()
async def eco(ctx, *, nombre_pj: str):
    uid=str(ctx.author.id); pj=get_pj(uid,nombre_pj)
    if not pj: return await ctx.send(f"❌ Personaje `{nombre_pj}` no encontrado.")
    asegurar_economia_pj(pj)
    arma=pj.get("arma_equipada","Arma Default"); efecto=EFECTOS_ARMAS.get(arma,{}).get("desc","")
    inv=pj.get("inventario",[])
    e=discord.Embed(title=f"🏦 BANCO DE {pj['nombre'].upper()}",color=discord.Color.gold())
    e.add_field(name="Dueño",value=ctx.author.mention,inline=True)
    e.add_field(name="Monedas",value=f"🪙 **{pj.get('monedas',100)}**",inline=True)
    e.add_field(name="Arma",value=f"🗡️ {arma}\n*{efecto}*",inline=False)
    if inv: e.add_field(name="Inventario",value=", ".join(inv),inline=False)
    if pj.get("foto_url",""): e.set_thumbnail(url=pj["foto_url"])
    e.set_footer(text="Usa el menú para comprar.")
    await ctx.send(embed=e,view=EcoView(ctx,pj))

@bot.command()
async def additem(ctx, precio: int, slot: str, nombre: str, *, descripcion: str):
    if slot not in ["arma","armadura","consumible"]: return await ctx.send("❌ Slot: `arma`, `armadura` o `consumible`.")
    tienda[nombre]={"precio":precio,"desc":descripcion,"slot":slot}
    if slot=="arma": EFECTOS_ARMAS[nombre]={"tipo":"daño_bonus","valor":0.10,"desc":descripcion}
    guardar_data_completa()
    emoji={"arma":"🗡️","armadura":"🛡️","consumible":"🧪"}[slot]
    await ctx.send(f"{emoji} **{nombre}** agregado. Precio:{precio} | {descripcion}")

@bot.command()
async def edititem(ctx, *, nombre: str):
    if nombre not in tienda: return await ctx.send(f"❌ Ítem `{nombre}` no existe.")
    item=tienda[nombre]
    class EditItemView(discord.ui.View):
        async def interaction_check(self, i): return i.user.id==ctx.author.id
        @discord.ui.button(label="💰 Cambiar Precio",style=discord.ButtonStyle.primary)
        async def precio_btn(self, i, b):
            await i.response.send_message("💰 Nuevo precio:")
            def chk(m): return m.author.id==ctx.author.id and m.channel.id==ctx.channel.id
            try:
                msg=await bot.wait_for("message",check=chk,timeout=30)
                item["precio"]=int(msg.content); guardar_data_completa()
                await ctx.send(f"✅ Precio de **{nombre}** → {item['precio']} monedas.")
            except (asyncio.TimeoutError,ValueError): await ctx.send("❌ Valor inválido.")
        @discord.ui.button(label="📝 Cambiar Descripción",style=discord.ButtonStyle.secondary)
        async def desc_btn(self, i, b):
            await i.response.send_message("📝 Nueva descripción:")
            def chk(m): return m.author.id==ctx.author.id and m.channel.id==ctx.channel.id
            try:
                msg=await bot.wait_for("message",check=chk,timeout=60)
                item["desc"]=msg.content
                if item.get("slot")=="arma" and nombre in EFECTOS_ARMAS: EFECTOS_ARMAS[nombre]["desc"]=msg.content
                guardar_data_completa(); await ctx.send(f"✅ Descripción de **{nombre}** actualizada.")
            except asyncio.TimeoutError: await ctx.send("⏰ Tiempo agotado.")
        @discord.ui.button(label="🏷️ Cambiar Slot",style=discord.ButtonStyle.secondary)
        async def slot_btn(self, i, b):
            sel=discord.ui.Select(placeholder="Nuevo slot...", options=[
                discord.SelectOption(label="arma",emoji="🗡️"), discord.SelectOption(label="armadura",emoji="🛡️"),
                discord.SelectOption(label="consumible",emoji="🧪"),
            ])
            async def sel_cb(i2):
                item["slot"]=i2.data["values"][0]; guardar_data_completa()
                await i2.response.send_message(f"✅ Slot de **{nombre}** → {item['slot']}.")
            sel.callback=sel_cb
            class V(discord.ui.View):
                async def interaction_check(self2, i2): return i2.user.id==ctx.author.id
            v=V(); v.add_item(sel)
            await i.response.send_message("Nuevo slot:",view=v,ephemeral=True)
    e=discord.Embed(title=f"✏️ EDITANDO ÍTEM: {nombre}",color=discord.Color.orange())
    e.add_field(name="Precio",value=str(item["precio"]),inline=True)
    e.add_field(name="Slot",value=item.get("slot","?"),inline=True)
    e.add_field(name="Descripción",value=item["desc"],inline=False)
    await ctx.send(embed=e,view=EditItemView())

@bot.command()
async def delitem(ctx, *, nombre: str):
    if nombre not in tienda: return await ctx.send(f"❌ Ítem `{nombre}` no existe.")
    class ConfirmDel(discord.ui.View):
        async def interaction_check(self, i): return i.user.id==ctx.author.id
        @discord.ui.button(label="✅ Eliminar",style=discord.ButtonStyle.danger)
        async def confirmar(self, i, b):
            self.stop(); del tienda[nombre]
            if nombre in EFECTOS_ARMAS: del EFECTOS_ARMAS[nombre]
            guardar_data_completa(); await i.response.send_message(f"🗑️ **{nombre}** eliminado.")
        @discord.ui.button(label="❌ Cancelar",style=discord.ButtonStyle.secondary)
        async def cancelar(self, i, b):
            self.stop(); await i.response.send_message("❌ Cancelado.",ephemeral=True)
    await ctx.send(f"⚠️ ¿Eliminar **{nombre}** de la tienda?",view=ConfirmDel())

# ==========================================
# MOTOR DE COMBATE
# ==========================================
def calc_arma_atk(pj, base):
    arma=pj.get("arma_equipada","Arma Default"); ef=EFECTOS_ARMAS.get(arma,EFECTOS_ARMAS["Arma Default"])
    if ef["tipo"] in ("daño_bonus","iniciativa"): return int(base*(1+ef["valor"])),f"🗡️{arma}+{int(ef['valor']*100)}%"
    return base,""

def calc_arma_def(pj, daño):
    arma=pj.get("arma_equipada","Arma Default"); ef=EFECTOS_ARMAS.get(arma,EFECTOS_ARMAS["Arma Default"])
    if ef["tipo"]=="bloqueo": b=int(daño*ef["valor"]); return max(1,daño-b),f"🛡️Bloqueó {b}"
    return daño,""

def calc_penetracion(pj_atk, daño, def_rival):
    arma=pj_atk.get("arma_equipada","Arma Default"); ef=EFECTOS_ARMAS.get(arma,EFECTOS_ARMAS["Arma Default"])
    if ef["tipo"]=="penetracion": bonus=int(def_rival*ef["valor"]*0.5); return daño+bonus,f"🔫Penetró+{bonus}"
    return daño,""

def usar_habilidad(hab):
    dados=hab.get("dados",2); umbral=hab.get("umbral",6)
    valor_tipo=hab.get("valor_tipo","dado"); valor_fijo=hab.get("valor_fijo",5)
    mult={"x1":1.0,"x1.5":1.5,"x2":2.0}.get(hab.get("multiplicador","x1"),1.0)
    resultados=[random.randint(1,10) for _ in range(dados)]
    aciertos=[r for r in resultados if r>=umbral]
    critico=len(aciertos)==dados and dados>1
    efecto=sum(r if valor_tipo=="dado" else valor_fijo for r in aciertos)
    if critico: efecto=int(efecto*mult)
    log=f"🎲{resultados} Aciertos({umbral}+):{aciertos}"
    if critico: log+=f" ✨CRÍTICO {hab['multiplicador']}"
    return efecto,log

class TargetSelect(discord.ui.Select):
    def __init__(self, combate, row=0):
        self.combate=combate
        vivos=[j for j in combate.jugadores if j.id!=combate.turno.id and combate.hp[j.id]>0]
        opts=[discord.SelectOption(label=combate.pjs[j.id]["nombre"],value=str(j.id),description=f"HP:{combate.hp[j.id]}/100 | {j.name}",emoji="🎯") for j in vivos]
        if not opts: opts=[discord.SelectOption(label="Nadie",value="none")]
        super().__init__(placeholder="Atacar a...",options=opts,row=row)
    async def callback(self, i):
        if i.user.id!=self.combate.turno.id: return await i.response.send_message("❌ No es tu turno.",ephemeral=True)
        if self.values[0]=="none": return await i.response.defer()
        target=next((j for j in self.combate.jugadores if j.id==int(self.values[0])),None)
        if not target: return
        pj_atk=self.combate.pjs[self.combate.turno.id]; pj_def=self.combate.pjs[target.id]
        dado,es_critico,daño_base,dado_txt=tirar_dado_ataque()
        if target.id==self.combate.ultimo_def:
            self.combate.consec+=1; mult=max(0.3,1.0-self.combate.consec*0.1)
            daño_base=int(daño_base*mult); ftxt=f"(Focus x{mult:.1f})"
        else:
            self.combate.ultimo_def=target.id; self.combate.consec=0; ftxt=""
        d,t1=calc_arma_atk(pj_atk,daño_base)
        d,t2=calc_penetracion(pj_atk,d,pj_def["stats"]["def"])
        esc=self.combate.escudos.get(target.id,0); t3=""
        if esc>0: ab=min(esc,d); d-=ab; self.combate.escudos[target.id]=esc-ab; t3=f"(Esc.abs.{ab})"
        d,t4=calc_arma_def(pj_def,d)
        self.combate.hp[target.id]=max(0,self.combate.hp[target.id]-d)
        extras=" ".join(filter(None,[t1,t2,t3,t4,ftxt]))
        critico_txt=" ✨**¡CRÍTICO!**" if es_critico else ""
        self.combate.log=(f"⚔️ **{pj_atk['nombre']}** → **{pj_def['nombre']}**\n{dado_txt}{critico_txt}\n💥 Daño final: **{d} HP** {extras}")
        self.combate.gif_url=None
        if await self.combate.chequear_fin(): return
        self.combate.rotar_turno(); await i.response.defer(); await self.combate.actualizar()

class HabSelect(discord.ui.Select):
    def __init__(self, combate, row=1):
        self.combate=combate; turno=combate.turno; pj=combate.pjs[turno.id]; pb=combate.pb[turno.id]
        opts=[]
        for slot,hab in pj["habilidades"].items():
            if hab and (int(slot)==1 or pj["nivel"]>=NIVELES_HABILIDADES.get(int(slot),1)):
                puede=pb>=hab["costo_pb"]
                opts.append(discord.SelectOption(label=f"Slot {slot}: {hab['nombre']} (PB:{hab['costo_pb']})",value=slot,description=f"Tipo:{hab['tipo']} Dados:{hab['dados']} Umbral:{hab['umbral']}+",emoji="✅" if puede else "❌"))
        if not opts: opts=[discord.SelectOption(label="Sin habilidades",value="none")]
        super().__init__(placeholder="Usar habilidad...",options=opts,row=row)
    async def callback(self, i):
        if i.user.id!=self.combate.turno.id: return await i.response.send_message("❌ No es tu turno.",ephemeral=True)
        slot=self.values[0]
        if slot=="none": return await i.response.defer()
        pj=self.combate.pjs[self.combate.turno.id]; hab=pj["habilidades"][slot]
        if not hab: return await i.response.defer()
        if self.combate.pb[self.combate.turno.id]<hab["costo_pb"]: return await i.response.send_message(f"❌ Necesitas {hab['costo_pb']} PB.",ephemeral=True)
        self.combate.pb[self.combate.turno.id]-=hab["costo_pb"]
        tipo=hab["tipo"]; rivales=[j for j in self.combate.jugadores if j.id!=self.combate.turno.id and self.combate.hp[j.id]>0]
        efecto,dado_log=usar_habilidad(hab); msg_hab=f"\n💬 *{hab['mensaje']}*" if hab.get("mensaje") else ""
        if tipo=="daño":
            for r in rivales:
                d,_=calc_arma_def(self.combate.pjs[r.id],efecto); self.combate.hp[r.id]=max(0,self.combate.hp[r.id]-d)
            self.combate.log=f"✨ **{pj['nombre']}** usó **{hab['nombre']}**!{msg_hab}\n{dado_log}\n💥 **{efecto}** daño a todos."
        elif tipo=="recuperacion":
            self.combate.hp[self.combate.turno.id]=min(100,self.combate.hp[self.combate.turno.id]+efecto)
            self.combate.log=f"💚 **{pj['nombre']}** usó **{hab['nombre']}**!{msg_hab}\n{dado_log}\n💚 Recuperó **{efecto}** HP."
        elif tipo=="defensa":
            self.combate.escudos[self.combate.turno.id]=efecto
            self.combate.log=f"🛡️ **{pj['nombre']}** usó **{hab['nombre']}**!{msg_hab}\n{dado_log}\n🛡️ Escudo de **{efecto}**."
        self.combate.gif_url=hab.get("url","") or None
        if await self.combate.chequear_fin(): return
        self.combate.rotar_turno(); await i.response.defer(); await self.combate.actualizar()

class CombateRPG(discord.ui.View):
    def __init__(self, jugadores, pjs, canal, modo, muerte=False):
        super().__init__(timeout=600)
        self.jugadores=jugadores; self.pjs=pjs; self.canal=canal; self.modo=modo; self.muerte=muerte
        self.hp={j.id:100 for j in jugadores}; self.pb={j.id:0 for j in jugadores}
        self.escudos={j.id:0 for j in jugadores}; self.gif_url=None; self.msg=None
        self.ultimo_def=None; self.consec=0; self.terminado=False; self._afk_task=None
        con_arco=[j for j in jugadores if EFECTOS_ARMAS.get(pjs[j.id].get("arma_equipada",""),{}).get("tipo")=="iniciativa"]
        self.turno=con_arco[0] if con_arco else random.choice(jugadores)
        self.log=f"🪙 Empieza: **{self.turno.name}** con **{pjs[self.turno.id]['nombre']}**!"; self._refresh()
    def _reset_afk(self):
        if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
        self._afk_task=asyncio.get_event_loop().create_task(self._afk_watcher())
    async def _afk_watcher(self):
        try:
            await asyncio.sleep(AFK_TIMEOUT)
            if self.terminado: return
            jugador_afk=self.turno; pj_afk=self.pjs[jugador_afk.id]
            self.hp[jugador_afk.id]=0
            self.log=f"⏰ **{jugador_afk.mention}** fue expulsado por AFK. **{pj_afk['nombre']}** cayó."
            self.gif_url=None
            if not await self.chequear_fin():
                self.rotar_turno(); await self.actualizar()
        except asyncio.CancelledError: pass
    def _refresh(self):
        self.clear_items(); self.add_item(TargetSelect(self,row=0)); self.add_item(HabSelect(self,row=1))
        sur=discord.ui.Button(label="🏳️ Rendirse",style=discord.ButtonStyle.secondary,row=2); sur.callback=self._surrender; self.add_item(sur)
    async def _surrender(self, i: discord.Interaction):
        if i.user.id not in [j.id for j in self.jugadores]: return await i.response.send_message("❌ No eres parte de este combate.",ephemeral=True)
        if self.hp.get(i.user.id,0)<=0: return await i.response.send_message("❌ Ya estás eliminado.",ephemeral=True)
        if self.terminado: return await i.response.defer()
        pj_rend=self.pjs[i.user.id]
        class ConfirmSurrender(discord.ui.View):
            async def interaction_check(self2, i2): return i2.user.id==i.user.id
            @discord.ui.button(label="✅ Sí, me rindo",style=discord.ButtonStyle.danger)
            async def confirmar(self2, i2, b):
                self2.stop(); await i2.response.defer()
                self.hp[i.user.id]=0; self.log=f"🏳️ **{i.user.mention}** se rindió. **{pj_rend['nombre']}** abandona."
                self.gif_url=None
                if not await self.chequear_fin(): self.rotar_turno(); await self.actualizar()
            @discord.ui.button(label="❌ Cancelar",style=discord.ButtonStyle.secondary)
            async def cancelar(self2, i2, b): self2.stop(); await i2.response.send_message("❌ Cancelado.",ephemeral=True)
        await i.response.send_message(f"⚠️ ¿Rendirte con **{pj_rend['nombre']}**?",view=ConfirmSurrender(),ephemeral=True)
    def rotar_turno(self):
        self.pb[self.turno.id]=min(10,self.pb[self.turno.id]+1)
        idx=self.jugadores.index(self.turno)
        while True:
            idx=(idx+1)%len(self.jugadores); self.turno=self.jugadores[idx]
            if self.hp[self.turno.id]>0: break
        self._reset_afk()
    async def chequear_fin(self):
        if self.terminado: return True
        vivos=[j for j in self.jugadores if self.hp[j.id]>0]
        if len(vivos)<=1:
            self.terminado=True
            if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
            self.stop(); canales_en_combate.discard(self.canal.id)
            if len(vivos)==1:
                ganador=vivos[0]; pj_g=self.pjs[ganador.id]
                pj_g["monedas"]=pj_g.get("monedas",100)+50
                pj_g["xp"]=pj_g.get("xp",0)+30; pj_g["pb_guardados"]=pj_g.get("pb_guardados",0)+2
                if pj_g["xp"]>=100: pj_g["nivel"]+=1; pj_g["xp"]=0; await self.canal.send(f"🎉 **{pj_g['nombre']}** subió al **Nivel {pj_g['nivel']}**!")
                if self.muerte:
                    for p in [j for j in self.jugadores if j.id!=ganador.id]:
                        self.pjs[p.id]["inutilizable"]=True
                        await self.canal.send(f"💀 **{self.pjs[p.id]['nombre']}** quedó **INUTILIZABLE**.")
                guardar_data_completa()
                e=discord.Embed(title=f"🏆 ¡{ganador.name} ganó!",color=discord.Color.gold())
                e.add_field(name="Personaje",value=pj_g["nombre"],inline=True)
                e.add_field(name="Recompensa",value="+50 🪙 | +30 XP | +2 PB",inline=True)
                if pj_g.get("foto_url",""): e.set_thumbnail(url=pj_g["foto_url"])
                await self.canal.send(embed=e)
            else:
                await self.canal.send("💀 ¡Todos cayeron! No hay ganador.")
            return True
        return False
    async def on_timeout(self):
        if not self.terminado:
            self.terminado=True; canales_en_combate.discard(self.canal.id)
            if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
            try: await self.canal.send("⏰ La pelea terminó por inactividad.")
            except: pass
    async def actualizar(self):
        self._refresh(); pj_turno=self.pjs[self.turno.id]
        e=discord.Embed(title=f"{'💀 PELEA A MUERTE' if self.muerte else '⚔️ ARENA'} — {self.modo}",
            description=f"📊 {self.log}\n\n👉 Turno: {self.turno.mention} **({pj_turno['nombre']})** · ⏱️ {AFK_TIMEOUT}s",
            color=discord.Color.dark_red() if self.muerte else discord.Color.red())
        for j in self.jugadores:
            pj=self.pjs[j.id]; esc=self.escudos.get(j.id,0); caido=self.hp[j.id]<=0
            e.add_field(name=f"{'💀' if caido else '🟢'} {j.name} — {pj['nombre']}",
                value=f"Clase:{pj['clase']}\nHP:**{self.hp[j.id]}/100**\nPB:`{self.pb[j.id]}`\n🗡️{pj.get('arma_equipada','Default')}"+(f"\n🛡️Esc:{esc}" if esc>0 else ""),inline=True)
        if self.gif_url:
            try: e.set_image(url=self.gif_url)
            except: pass
        if pj_turno.get("foto_url",""):
            try: e.set_thumbnail(url=pj_turno["foto_url"])
            except: pass
        if self.msg:
            try: await self.msg.delete()
            except: pass
        try: self.msg=await self.canal.send(embed=e,view=self)
        except Exception as err:
            print(f"[ERROR] {err}"); self.msg=await self.canal.send(f"⚔️ Turno de {self.turno.mention}",view=self)
        self._reset_afk()

class FightMenu(discord.ui.View):
    def __init__(self, ctx, oponentes):
        super().__init__(timeout=180)
        self.ctx=ctx; self.participantes=[ctx.author]+list(oponentes); self.iniciando=False
    async def interaction_check(self, i):
        if i.user.id not in [p.id for p in self.participantes]:
            await i.response.send_message("❌ No eres parte de esta pelea.",ephemeral=True); return False
        return True
    async def _iniciar(self, i, modo, req, muerte=False):
        if self.iniciando: return await i.response.send_message("⏳ Ya se está iniciando...",ephemeral=True)
        if len(self.participantes)!=req: return await i.response.send_message(f"❌ {modo} necesita {req} jugadores.",ephemeral=True)
        if self.ctx.channel.id in canales_en_combate: return await i.response.send_message("❌ Ya hay una pelea en curso en este canal.",ephemeral=True)
        selecciones_auto={}
        for p in self.participantes:
            uid=str(p.id); lista=personajes.get(uid,[])
            validos=[pj for pj in lista if not pj.get("inutilizable")]
            if not validos: return await i.response.send_message(f"❌ {p.mention} no tiene personajes disponibles.",ephemeral=True)
            if len(validos)==1: asegurar_economia_pj(validos[0]); selecciones_auto[p.id]=validos[0]
        self.iniciando=True; self.stop(); canales_en_combate.add(self.ctx.channel.id)
        try: await i.response.defer()
        except: pass
        try:
            if len(selecciones_auto)==len(self.participantes):
                arena=CombateRPG(self.participantes,selecciones_auto,self.ctx.channel,modo,muerte=muerte)
                await arena.actualizar()
            else:
                async def iniciar_combate(selecciones):
                    arena=CombateRPG(self.participantes,selecciones,self.ctx.channel,modo,muerte=muerte)
                    await arena.actualizar()
                e=discord.Embed(title="👤 SELECCIÓN DE PERSONAJE",description="Cada jugador elige qué personaje usar:",color=discord.Color.blurple())
                vista_sel=SeleccionPJView(self.participantes,self.ctx.channel,iniciar_combate)
                vista_sel.selecciones=selecciones_auto.copy()
                await self.ctx.channel.send(embed=e,view=vista_sel)
        except Exception as err:
            canales_en_combate.discard(self.ctx.channel.id)
            import traceback; traceback.print_exc()
            try: await self.ctx.channel.send(f"❌ Error al iniciar: `{err}`\nUsa `;resetcanal` si el canal quedó bloqueado.")
            except: pass
    @discord.ui.button(label="1v1",style=discord.ButtonStyle.danger)
    async def b1(self,i,b): await self._iniciar(i,"1v1",2)
    @discord.ui.button(label="1v1v1",style=discord.ButtonStyle.primary)
    async def b2(self,i,b): await self._iniciar(i,"1v1v1",3)
    @discord.ui.button(label="2v2",style=discord.ButtonStyle.success)
    async def b3(self,i,b): await self._iniciar(i,"2v2",4)
    @discord.ui.button(label="💀 Pelea a Muerte",style=discord.ButtonStyle.danger,row=1)
    async def b4(self,i,b): await self._iniciar(i,"Pelea a Muerte",2,muerte=True)

@bot.command()
async def fight(ctx, *oponentes: discord.Member):
    if not oponentes: return await ctx.send("❌ Menciona a tu rival. Ejemplo: `;fight @usuario`")
    oponentes_limpios=[o for o in oponentes if o.id!=ctx.author.id]
    if not oponentes_limpios: return await ctx.send("❌ No puedes pelear contra ti mismo.")
    participantes=[ctx.author]+oponentes_limpios
    info=f"👥 Participantes: {' vs '.join(p.mention for p in participantes)}"
    await ctx.send(f"🏟️ **SELECCIÓN DE ARENA:**\n{info}",view=FightMenu(ctx,oponentes_limpios))

# ==========================================
# BOSS POR TURNOS CON SALA DE ESPERA
# ==========================================
boss_salas={}

class BossSala(discord.ui.View):
    def __init__(self, ctx, max_jugadores):
        super().__init__(timeout=120)
        self.ctx=ctx; self.max_j=max_jugadores; self.jugadores=[ctx.author]; self.msg=None
    async def actualizar_sala(self):
        e=discord.Embed(title="👹 SALA DE ESPERA — BOSS RAID",color=discord.Color.dark_orange())
        e.add_field(name="Jugadores",value="\n".join(f"• {j.mention}" for j in self.jugadores),inline=False)
        e.add_field(name="Plazas",value=f"{len(self.jugadores)}/{self.max_j}",inline=True)
        e.set_footer(text="Únete con el botón de abajo.")
        if self.msg:
            try: await self.msg.edit(embed=e,view=self)
            except: self.msg=await self.ctx.channel.send(embed=e,view=self)
        else: self.msg=await self.ctx.channel.send(embed=e,view=self)
    @discord.ui.button(label="⚔️ Unirse al Raid",style=discord.ButtonStyle.success)
    async def unirse(self, i: discord.Interaction, b):
        if i.user in self.jugadores: return await i.response.send_message("❌ Ya estás en la sala.",ephemeral=True)
        uid=str(i.user.id); validos=[pj for pj in personajes.get(uid,[]) if not pj.get("inutilizable")]
        if not validos: return await i.response.send_message("❌ No tienes personajes disponibles.",ephemeral=True)
        self.jugadores.append(i.user); await i.response.defer(); await self.actualizar_sala()
        if len(self.jugadores)>=self.max_j:
            self.stop(); del boss_salas[self.ctx.channel.id]; await self._fase_seleccion()
    @discord.ui.button(label="▶️ Iniciar Ya",style=discord.ButtonStyle.primary)
    async def iniciar_ya(self, i: discord.Interaction, b):
        if i.user.id!=self.ctx.author.id: return await i.response.send_message("❌ Solo el creador puede iniciar.",ephemeral=True)
        if len(self.jugadores)<2: return await i.response.send_message("❌ Necesitas al menos 2 jugadores.",ephemeral=True)
        self.stop()
        if self.ctx.channel.id in boss_salas: del boss_salas[self.ctx.channel.id]
        await i.response.defer(); await self._fase_seleccion()
    async def _fase_seleccion(self):
        async def iniciar_raid(selecciones):
            raid=BossRaid(self.jugadores,selecciones,self.ctx.channel); await raid.actualizar()
        e=discord.Embed(title="👤 SELECCIÓN DE PERSONAJE — BOSS RAID",description="Cada jugador elige qué personaje lleva al raid:",color=discord.Color.blurple())
        vista_sel=SeleccionPJView(self.jugadores,self.ctx.channel,iniciar_raid)
        await self.ctx.channel.send(embed=e,view=vista_sel)

class BossRaid(discord.ui.View):
    def __init__(self, jugadores, pjs, canal):
        super().__init__(timeout=600)
        self.jugadores=jugadores; self.pjs=pjs; self.canal=canal
        self.boss_hp=1000; self.turno_idx=0
        self.daño_total={j.id:0 for j in jugadores}; self.hp_jugadores={j.id:100 for j in jugadores}
        self.pb={j.id:0 for j in jugadores}; self.escudos={j.id:0 for j in jugadores}
        self.gif_url=None; self.msg=None; self.terminado=False; self._afk_task=None
        self.log=f"¡El Boss Ancestral aparece! Turno de **{pjs[jugadores[0].id]['nombre']}**."
        self._refresh()
    @property
    def turno(self): return self.jugadores[self.turno_idx%len(self.jugadores)]
    def _reset_afk(self):
        if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
        self._afk_task=asyncio.get_event_loop().create_task(self._afk_watcher())
    async def _afk_watcher(self):
        try:
            await asyncio.sleep(AFK_TIMEOUT)
            if self.terminado: return
            jugador_afk=self.turno; pj_afk=self.pjs[jugador_afk.id]
            self.hp_jugadores[jugador_afk.id]=0; self.log=f"⏰ **{jugador_afk.mention}** fue expulsado por AFK."
            self.gif_url=None; self.rotar()
            intentos=0
            while self.hp_jugadores[self.turno.id]<=0 and intentos<len(self.jugadores): self.rotar(); intentos+=1
            if all(self.hp_jugadores[j.id]<=0 for j in self.jugadores):
                self.terminado=True; self.stop(); canales_en_combate.discard(self.canal.id)
                await self.canal.send("💀 **¡El Boss venció a todos!**"); return
            await self.actualizar()
        except asyncio.CancelledError: pass
    async def on_timeout(self):
        if not self.terminado:
            self.terminado=True; canales_en_combate.discard(self.canal.id)
            if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
            try: await self.canal.send("⏰ El Boss Raid terminó por inactividad.")
            except: pass
    def rotar(self): self.pb[self.turno.id]=min(10,self.pb[self.turno.id]+1); self.turno_idx+=1
    def _refresh(self):
        self.clear_items()
        b_atk=discord.ui.Button(label="⚔️ Atacar al Boss",style=discord.ButtonStyle.danger,row=0); b_atk.callback=self._atacar_boss; self.add_item(b_atk)
        pj=self.pjs[self.turno.id]; pb=self.pb[self.turno.id]; opts=[]
        for slot,hab in pj["habilidades"].items():
            if hab and (int(slot)==1 or pj["nivel"]>=NIVELES_HABILIDADES.get(int(slot),1)):
                puede=pb>=hab["costo_pb"]
                opts.append(discord.SelectOption(label=f"Slot {slot}: {hab['nombre']} (PB:{hab['costo_pb']})",value=slot,emoji="✅" if puede else "❌"))
        if opts:
            sel=discord.ui.Select(placeholder="Usar habilidad...",options=opts,row=1); sel.callback=self._usar_hab; self.add_item(sel)
    async def _atacar_boss(self, i: discord.Interaction):
        if i.user.id!=self.turno.id: return await i.response.send_message("❌ No es tu turno.",ephemeral=True)
        pj=self.pjs[self.turno.id]; dado,es_critico,daño_base,dado_txt=tirar_dado_ataque()
        d,txt=calc_arma_atk(pj,daño_base); critico_txt=" ✨**¡CRÍTICO!**" if es_critico else ""
        self.boss_hp=max(0,self.boss_hp-d); self.daño_total[self.turno.id]+=d
        self.log=f"⚔️ **{pj['nombre']}** golpeó al Boss\n{dado_txt}{critico_txt}\n💥 **{d} HP** de daño. {txt}"
        self.gif_url=None
        if self.boss_hp<=0: await i.response.defer(); await self._fin_boss(); return
        daño_boss=random.randint(8,20); d_def,txt_def=calc_arma_def(pj,daño_boss)
        esc=self.escudos.get(self.turno.id,0)
        if esc>0: ab=min(esc,d_def); d_def-=ab; self.escudos[self.turno.id]=esc-ab
        self.hp_jugadores[self.turno.id]=max(0,self.hp_jugadores[self.turno.id]-d_def)
        self.log+=f"\n👹 Boss contraatacó a **{pj['nombre']}** por **{d_def} HP**. {txt_def}"
        if self.hp_jugadores[self.turno.id]<=0: self.log+=f"\n💀 **{pj['nombre']}** cayó!"
        self.rotar(); intentos=0
        while self.hp_jugadores[self.turno.id]<=0 and intentos<len(self.jugadores): self.rotar(); intentos+=1
        if all(self.hp_jugadores[j.id]<=0 for j in self.jugadores):
            if not self.terminado:
                self.terminado=True; self.stop(); canales_en_combate.discard(self.canal.id)
                if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
            await i.response.defer(); await self.canal.send("💀 **¡El Boss venció a todos!**"); return
        await i.response.defer(); await self.actualizar()
    async def _usar_hab(self, i: discord.Interaction):
        if i.user.id!=self.turno.id: return await i.response.send_message("❌ No es tu turno.",ephemeral=True)
        slot=i.data["values"][0]; pj=self.pjs[self.turno.id]; hab=pj["habilidades"][slot]
        if not hab: return await i.response.defer()
        if self.pb[self.turno.id]<hab["costo_pb"]: return await i.response.send_message(f"❌ Necesitas {hab['costo_pb']} PB.",ephemeral=True)
        self.pb[self.turno.id]-=hab["costo_pb"]; efecto,dado_log=usar_habilidad(hab)
        tipo=hab["tipo"]; msg_h=f"\n💬 *{hab['mensaje']}*" if hab.get("mensaje") else ""
        if tipo=="daño": self.boss_hp=max(0,self.boss_hp-efecto); self.daño_total[self.turno.id]+=efecto; self.log=f"✨ **{pj['nombre']}** usó **{hab['nombre']}**!{msg_h}\n{dado_log}\n💥 Boss recibió **{efecto}**."
        elif tipo=="recuperacion": self.hp_jugadores[self.turno.id]=min(100,self.hp_jugadores[self.turno.id]+efecto); self.log=f"💚 **{pj['nombre']}** usó **{hab['nombre']}**!{msg_h}\n{dado_log}\n💚 Recuperó **{efecto}** HP."
        elif tipo=="defensa": self.escudos[self.turno.id]=efecto; self.log=f"🛡️ **{pj['nombre']}** usó **{hab['nombre']}**!{msg_h}\n{dado_log}\n🛡️ Escudo **{efecto}**."
        self.gif_url=hab.get("url","") or None
        if self.boss_hp<=0: await i.response.defer(); await self._fin_boss(); return
        self.rotar(); await i.response.defer(); await self.actualizar()
    async def _fin_boss(self):
        if self.terminado: return
        self.terminado=True
        if self._afk_task and not self._afk_task.done(): self._afk_task.cancel()
        self.stop(); canales_en_combate.discard(self.canal.id)
        ranking=sorted(self.daño_total.items(),key=lambda x:x[1],reverse=True); mvp_id=ranking[0][0]
        e=discord.Embed(title="🏆 ¡EL BOSS FUE DERROTADO!",color=discord.Color.gold()); lineas=[]
        for pos,(jid,daño) in enumerate(ranking,1):
            j=next(x for x in self.jugadores if x.id==jid); pj=self.pjs[jid]
            xp=80 if jid==mvp_id else 20; mon=150 if jid==mvp_id else 30
            pj["xp"]=pj.get("xp",0)+xp; pj["monedas"]=pj.get("monedas",100)+mon
            if pj["xp"]>=100: pj["nivel"]+=1; pj["xp"]=0; await self.canal.send(f"🎉 **{pj['nombre']}** subió al **Nivel {pj['nivel']}**!")
            lineas.append(f"{'👑' if jid==mvp_id else f'{pos}.'} {j.mention} con **{pj['nombre']}** — **{daño} daño** | +{xp} XP | +{mon} 🪙")
        guardar_data_completa()
        e.add_field(name="📊 Ranking de Daño",value="\n".join(lineas),inline=False)
        e.set_footer(text="El MVP (más daño) recibe el mayor premio.")
        mvp_pj=self.pjs[mvp_id]
        if mvp_pj.get("foto_url",""): e.set_thumbnail(url=mvp_pj["foto_url"])
        await self.canal.send(embed=e)
    async def actualizar(self):
        self._refresh(); barra="█"*(self.boss_hp//100)+"░"*(10-self.boss_hp//100); pj_turno=self.pjs[self.turno.id]
        e=discord.Embed(title="👹 BOSS RAID POR TURNOS",description=f"**Boss HP:** `{barra}` {self.boss_hp}/1000\n\n📊 {self.log}\n\n👉 Turno: {self.turno.mention} **({pj_turno['nombre']})**",color=discord.Color.dark_purple())
        for j in self.jugadores:
            pj=self.pjs[j.id]; esc=self.escudos.get(j.id,0); hp=self.hp_jugadores[j.id]; estado="💀" if hp<=0 else "🟢"
            e.add_field(name=f"{estado} {j.name} — {pj['nombre']}",value=f"HP:**{hp}/100** PB:{self.pb[j.id]}\n🗡️{pj.get('arma_equipada','Default')}\n💥Daño:{self.daño_total[j.id]}"+(f"\n🛡️Esc:{esc}" if esc>0 else ""),inline=True)
        if self.gif_url: e.set_image(url=self.gif_url)
        if pj_turno.get("foto_url",""): e.set_thumbnail(url=pj_turno["foto_url"])
        if self.msg:
            try: await self.msg.delete()
            except: pass
        self.msg=await self.canal.send(embed=e,view=self); self._reset_afk()

@bot.command()
async def boss(ctx, max_jugadores: int=4):
    if ctx.channel.id in canales_en_combate: return await ctx.send("❌ Ya hay una pelea en curso en este canal.")
    if max_jugadores<2 or max_jugadores>10: return await ctx.send("❌ El número debe ser entre 2 y 10.")
    canales_en_combate.add(ctx.channel.id)
    sala=BossSala(ctx,max_jugadores); boss_salas[ctx.channel.id]=sala; await sala.actualizar_sala()

# ==========================================
# RESET DE CANAL
# ==========================================
@bot.command()
@commands.has_permissions(manage_messages=True)
async def resetcanal(ctx):
    if ctx.channel.id in canales_en_combate:
        canales_en_combate.discard(ctx.channel.id); await ctx.send("✅ Canal liberado.")
    else: await ctx.send("ℹ️ Este canal no tenía ninguna pelea en curso.")

@resetcanal.error
async def resetcanal_error(ctx, error):
    if isinstance(error,commands.MissingPermissions): await ctx.send("❌ Necesitas el permiso **Gestionar mensajes**.")

keep_alive()
# ==========================================
# EJECUCIÓN
# ==========================================
bot.run(os.getenv("Token_DE_DIscord"))