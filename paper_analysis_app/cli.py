"""
CLI Entry Point for paper-bg-agent

Supports both interactive chat mode and MCP server mode.
"""

import asyncio
import argparse
from typing import Optional

def run_mcp_server(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8000):
    """Run the MCP server."""
    from paper_analysis_app.mcp_server import run_server
    run_server(transport, host=host, port=port)

def run_a2a_server(host: str = "127.0.0.1", port: int = 8072, provider: Optional[str] = None, model: Optional[str] = None):
    """Run the A2A server."""
    from paper_analysis_app.a2a_server import run_a2a_server as _run
    _run(host=host, port=port, provider=provider, model=model)

async def run_chat_mode(
    user_id: str = "default_user",
    provider: Optional[str] = None,
    model: Optional[str] = None,
):
    """Run interactive chat mode with the paper analysis orchestrator."""
    from paper_analysis_app.agent import create_paper_analysis_session, chat

    print("Paper Analysis Agent - Interactive Mode")
    print("=" * 50)
    print("Type 'quit' or 'exit' to end the session.")
    print()

    # Create session
    runner, session = await create_paper_analysis_session(
        user_id=user_id,
        provider=provider,
        model=model,
    )

    print("Session started. You can now chat with the paper analysis agent.")
    print()

    # Interactive loop
    while True:
        try:
            user_input = input("You: ").strip()

            if not user_input:
                continue

            if user_input.lower() in ("quit", "exit", "q"):
                print("Goodbye!")
                break

            # Get response from agent
            response = await chat(runner, user_id, session.id, user_input)

            print(f"\nAgent: {response}\n")

        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except EOFError:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"\nError: {e}\n")


def main():
    parser = argparse.ArgumentParser(prog="paper-bg-agent")
    parser.add_argument("--mode", choices=["chat", "mcp", "a2a"], default="mcp")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="streamable-http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8071)
    parser.add_argument("--user-id", default="default_user")
    parser.add_argument("--provider", default=None)
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    if args.mode == "mcp":
        # MCP stdio server owns the process/event loop.
        run_mcp_server(args.transport, host=args.host, port=args.port)
    elif args.mode == "a2a":
        run_a2a_server(host=args.host, port=args.port, provider=args.provider, model=args.model)
    else:
        asyncio.run(
            run_chat_mode(
                user_id=args.user_id,
                provider=args.provider,
                model=args.model,
            )
        )

if __name__ == "__main__":
    main()
