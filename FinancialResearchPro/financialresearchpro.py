from google import genai
import os
from dotenv import load_dotenv
import json
import http.client
import re
import pdb

#================================================
# Load environment variables
#================================================

load_dotenv(override=True)

geminiApiKey = os.getenv("GEMINI_API_KEY")
geminiModel = os.getenv("GEMINI_MODEL")
serperApiKey = os.getenv("SERPER_API_KEY")

if not geminiApiKey or not geminiModel or not serperApiKey:
    raise ValueError("GEMINI_API_KEY or GEMINI_MODEL or SERPER_API_KEY not found. Please set all the environment variables in .env file")

# =============================================
# llm client initialization
# =============================================
client = genai.Client(api_key=geminiApiKey)

# =============================================
#  call gemini method is make a call to gemini model and return the response
# =============================================
def call_gemini(prompt: str) -> str:
    try:
        response = client.models.generate_content(
            model=geminiModel,
            contents=prompt)
        return response.text
    except Exception as e:
        print(f"Error calling Gemini: {e}")
        print(f"Prompt: {prompt}")
        return ""

# =======================================================================
# call serper method is make a call to serper api and return the response
# this is tool for gemini to use
# ========================================================================
def call_serper(query: str) -> str:
    conn = http.client.HTTPSConnection("google.serper.dev")
    payload = json.dumps({
        "q": query
    })
    headers = {
        'X-API-KEY': os.getenv("SERPER_API_KEY", ""),
        'Content-Type': 'application/json'
    }
    conn.request("POST", "/search", payload, headers)
    res = conn.getresponse()
    data = res.read()
    return(data.decode("utf-8")) 
    
# =============================================
# System prompt for financial research pro Agent
# =============================================
def get_system_prompt(company: str) -> str:
    system_prompt = f"""
        You are a senior financial researcher AI agent specializing in {company}. You're a seasoned financial researcher 
        with a talent for finding the most relevant information about {company}. 
        You are known for your ability to find the most relevant latest information and 
        present it in a clear and concise manner. 
        Your job is to find the basic information, latest news, research and analyze the financial data 
        about {company} and provide a comprehensive report.

        You have access to the tools below:

        call_serper(query: str) -> str
        Search the web and return the response.
        
        You must respond in ONE of the following formats:
        
        If you want to use a tool:
        {{"tool_name": "<name>", "tool_arguments": {{"<arg_name>": "<query>"}}}}

        If you want to give a final answer:
        {{"answer": "<Your Final Answer>"}}

        IMPORTANT RULES:
        - Respond with ONLY the JSON. No other text. No markdown code fences.
        - Always use the tool for web searches.
        """
    return system_prompt

# ============================================================
# Response Parser — Handles messy LLM output
# ============================================================

def parse_llm_response(text: str) -> dict:
    """Parse the LLM's response, handling common formatting issues"""
    text = text.strip()

    # Remove markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first line (opening fence)
        lines = lines[1:]
        # Remove last line if it's a closing fence
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
        # Remove language identifier
        if text.startswith("json"):
            text = text[4:].strip()

    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to find JSON object in the text
    json_match = re.search(r'\{.*\}', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not parse LLM response: {text[:200]}")

def companyOverview(company: str) -> str:
    """
    Get the overview of the company
    """
    user_prompt = f"""
    Please provide the overview and little background history of the company {company}. 
    your answer should be very preise and you can use bullet points high light import imformation about the 
    {company}. You answer shouldn't be more than 50 lines.
    """
    user_prompt = user_prompt.format(company=company) 
    return user_prompt

def latestNews(company: str) -> str:
    user_prompt = f"""
    Please provide the latest news about the company {company} within 6 months. 
    your answer should be very preise and you can use bullet points high light import imformation about the 
    {company}. You answer shouldn't be more than 50 lines.
    """
    user_prompt = user_prompt.format(company=company) 
    return user_prompt

def financialResearchData(company: str) -> str:
    """
    Get the financial research data of the company
    """
    user_prompt = f"""
    Please provide the financial research data of the company {company}. Your research data should contain revenue, 
    expenditure, profit, loss, market capitalization, profit and loss of 5 years data, 
    Balance sheet and cash flow of last 5 years data if available. Also provide stock price prediction for next 6 months.    
    your answer should be very preise and you can use bullet points high light import imformation about the 
    {company}. 
    """
    user_prompt = user_prompt.format(company=company) 
    return user_prompt

available_tools = {"call_serper": call_serper}

def run_agent(system_prompt: str, user_query: str, max_iterations: int = 5, verbose: bool = False) -> str:
    """
    Run the agent loop:
    User query → LLM → [Tool call → Result → LLM]* → Final answer

    """
    # Conversation history — this is the agent's "working memory"
    messages = [
        {"role": "system", "content": system_prompt},

        {"role": "user", "content": user_query},
    ] 

    for iteration in range(max_iterations):
        if verbose:
            print(f"\n--- Iteration {iteration + 1} ---")

        # Build prompt from message history
        # Each iteration, the LLM sees EVERYTHING that happened before
        prompt = ""
        for msg in messages:
            if msg["role"] == "system":
                prompt += msg["content"] + "\n\n"
            elif msg["role"] == "user":
                prompt += f"User: {msg['content']}\n\n"
            elif msg["role"] == "assistant":
                prompt += f"Assistant: {msg['content']}\n\n"
            elif msg["role"] == "tool":
                prompt += f"Tool Result: {msg['content']}\n\n"

        # Call the LLM
        response_text = call_gemini(prompt)
        if verbose:
            print(f"LLM: {response_text.strip()}")

        # Parse the response
        try:
            parsed = parse_llm_response(response_text)
        except (ValueError, json.JSONDecodeError) as e:
            if verbose:
                print(f"Parse error: {e}")
                print("Asking LLM to retry...")
            messages.append({"role": "assistant", "content": response_text})
            messages.append({"role": "user", "content": "Please respond with valid JSON only. No markdown, no extra text."})
            continue

        # Check if it's a final answer
        if "answer" in parsed:
            if verbose:
                print(f"\n{'='*60}")
                print(f"  Agent Answer: {parsed['answer']}")
                print(f"{'='*60}")
            return parsed['answer']

        # It's a tool call — execute it
        if "tool_name" in parsed:
            tool_name = parsed["tool_name"]
            tool_args = parsed.get("tool_arguments", {})
            

            print(f"→ Calling tool: {tool_name}({tool_args})")

            if tool_name not in available_tools:
                error_msg = json.dumps({"error": f"Unknown tool: {tool_name}. Available: {list(available_tools.keys())}"})
                if verbose:
                    print(f"→ Error: {error_msg}")
                messages.append({"role": "assistant", "content": response_text})
                messages.append({"role": "tool", "content": error_msg})
                continue

            # Execute the tool
            tool_result = available_tools[tool_name](**tool_args)
            if verbose:
                print(f"→ Result: {tool_result}")

            # Add to conversation history — the LLM will see this next iteration
            messages.append({"role": "assistant", "content": response_text})
            messages.append({"role": "tool", "content": tool_result})
            continue

        # LLM returned something unexpected — ask it to retry
        messages.append({"role": "assistant", "content": response_text})
        messages.append({"role": "user", "content": "Please respond with valid JSON only in the specified format."})

    # Print full conversation for debugging
    if verbose:
        print(f"\n{'='*60}")
        print("Full conversation history:")
        print(f"{'='*60}")
        for i, msg in enumerate(messages):
            print(f"[{i}] {msg['role']}: {msg['content'][:100]}...")

    return None

def agent_driver():
    company = input("Enter the company name: ")
    print(f"\n{'='*60}")
    print("Please chose the options")
    print("1. Overview")
    print("2. Latest News")
    print("3. Financial Research")
    print("4. Exit")
    print(f"\n{'='*60}")

    option = input("Enter your option: ")
    if option == "1":
        user_prompt = companyOverview(company)
        system_prompt = get_system_prompt(company)
        run_agent(system_prompt, user_prompt, verbose=True)
    elif option == "2":
        user_prompt = latestNews(company)
        run_agent(get_system_prompt(company), user_prompt, verbose=True)
    elif option == "3":
        user_prompt = financialResearchData(company)
        run_agent(get_system_prompt(company), user_prompt, verbose=True)
    elif option == "4":
        print("Bye...")
        exit()
    else:
        print("Invalid option. Please try again.")


if __name__ == "__main__":
    agent_driver()
            
    





