import asyncio
import websockets
import json
import sqlite3

conn = sqlite3.connect("chat.db")
cursor = conn.cursor()

# Tablas
cursor.execute("""
CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sala TEXT,
    usuario TEXT,
    mensaje TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS usuarios_permitidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sala TEXT,
    usuario TEXT
)
""")
conn.commit()

rooms = {}

async def handler(websocket):
    try:
        async for message in websocket:
            data = json.loads(message)
            tipo = data.get("type", "message")
            room = data.get("room")
            user = data.get("user")
            msg = data.get("msg")

            if tipo == "login":
                # Siempre incluir sala general
                cursor.execute("SELECT sala FROM usuarios_permitidos WHERE usuario=?", (user,))
                salas = [row[0] for row in cursor.fetchall()]
                salas.append("General")
                await websocket.send(json.dumps({"type": "rooms", "rooms": salas}))

            elif tipo == "message":
                # Validar permisos (General siempre permitido)
                if room != "General":
                    cursor.execute("SELECT 1 FROM usuarios_permitidos WHERE sala=? AND usuario=?", (room, user))
                    autorizado = cursor.fetchone()
                    if not autorizado:
                        await websocket.send(json.dumps({"error": "No tienes permiso para hablar en esta sala"}))
                        continue

                # Guardar mensaje
                cursor.execute("INSERT INTO mensajes (sala, usuario, mensaje) VALUES (?, ?, ?)", (room, user, msg))
                conn.commit()
                cursor.execute("SELECT timestamp FROM mensajes WHERE id = last_insert_rowid()")
                ts = cursor.fetchone()[0]

                if room not in rooms:
                    rooms[room] = set()
                rooms[room].add(websocket)

                # Reenviar mensaje
                for client in rooms[room]:
                    await client.send(json.dumps({"user": user, "msg": msg, "room": room, "time": ts}))

            elif tipo == "history":
                cursor.execute("SELECT usuario, mensaje, timestamp FROM mensajes WHERE sala=? ORDER BY id ASC", (room,))
                for u, m, ts in cursor.fetchall():
                    await websocket.send(json.dumps({"user": u, "msg": m, "room": room, "time": ts}))
    finally:
        for room in rooms.values():
            room.discard(websocket)

async def main():
    async with websockets.serve(handler, "0.0.0.0", 8765):
        print("Servidor iniciado en ws://localhost:8765")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
