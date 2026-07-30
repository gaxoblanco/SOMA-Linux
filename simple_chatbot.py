"""
simple_chatbot.py — Shim de compatibilidad.

Antes este archivo tenía 770 líneas. Ahora la lógica vive en el
paquete soma/ y este archivo solo re-exporta ImprovedAgent para que
app.py (y cualquier otro import existente) siga funcionando sin cambios.

  from simple_chatbot import ImprovedAgent   # sigue funcionando
  from soma import ImprovedAgent             # forma nueva (preferida)
"""

from soma import ImprovedAgent

__all__ = ["ImprovedAgent"]


# ==================== MAIN LOOP (modo CLI interactivo) ====================

def main():
    """Loop interactivo para usar desde terminal."""

    print("\n" + "=" * 80)
    print("🤖 CHATBOT LINUX - SOMA Agent (modo CLI)")
    print("=" * 80)
    print("""
Soy un chatbot que ejecuta comandos Linux en tiempo real.

TODO se guarda en: /app/workspace/

Comandos especiales:
  • exit/quit/salir → Terminar
  • undo → Deshacer último comando
  • history → Ver últimos comandos
  • stats → Ver estadísticas
  • validate json archivo.json → Validar JSON
  • validate csv archivo.csv → Validar CSV
""")
    print("=" * 80 + "\n")

    agent = ImprovedAgent()

    while True:
        try:
            user_input = input("> ").strip()

            if not user_input:
                continue

            if user_input.lower() in ['exit', 'quit', 'salir']:
                print("\n👋 ¡Hasta luego!\n")
                break

            if user_input.lower() == 'history':
                agent.show_history()
                continue

            if user_input.lower() == 'stats':
                print("\n📊 Estadísticas:")
                for key, value in agent.get_statistics().items():
                    print(f"  {key}: {value}")
                print()
                continue

            if user_input.lower() == 'undo':
                print(agent.undo_last())
                print()
                continue

            if user_input.lower().startswith('validate json '):
                path = user_input.replace('validate json ', '').strip()
                _, msg = agent.validate_json(path)
                print(msg + "\n")
                continue

            if user_input.lower().startswith('validate csv '):
                path = user_input.replace('validate csv ', '').strip()
                _, msg = agent.validate_csv(path)
                print(msg + "\n")
                continue

            # Comando normal
            respuesta, exit_code, output = agent.execute_command(user_input)
            print(f"\n{respuesta}")
            if output:
                print(f"\n📋 Output:\n{output}")
            print()

        except KeyboardInterrupt:
            print("\n\n👋 ¡Hasta luego!\n")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}\n")


if __name__ == "__main__":
    main()