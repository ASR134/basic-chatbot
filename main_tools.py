from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END, add_messages
from dotenv import load_dotenv
from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage, HumanMessage, AIMessageChunk
from langgraph.checkpoint.sqlite import SqliteSaver
import sqlite3
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_tavily import TavilySearch
import httpx
from langchain_core.tools import tool


load_dotenv()

#******************************** Tools ****************************

# 1st tool
search_tool = TavilySearch()


# 2nd tool
@tool
def get_weather(city: str):
    """"
        This function takes a city as an argument and gives current weather information of that city.
    """

    # we will use open meteo's api to get weather information. it requires no api key.
    # step1 -> first we will use open meteo's geocoding api to get coordinates for the city
    # step2 -> then we will pass those coordinates to open meteo's weather api to get weather information

    geocodin_url = "https://geocoding-api.open-meteo.com/v1/search"

    geocoding_params = { # query parameters
        "name" : city,
        "count" : 1, # this gives information about only 1 city.
    }

    response = httpx.get(
        url = geocodin_url,
        params = geocoding_params,
    )

    result = response.json()

    latitude = result["results"][0]["latitude"]
    longitude = result["results"][0]["longitude"]

    weather_url = "https://api.open-meteo.com/v1/forecast"

    weather_params = {
        "latitude" : latitude,
        "longitude" : longitude,
        "current" : "temperature_2m,wind_speed_10m,weather_code",
    }

    response = httpx.get(
        url = weather_url,
        params=weather_params,
    )
    
    return response.json()


tools = [search_tool, get_weather]

#******************************** Model *************************** 

model = ChatGoogleGenerativeAI(
    model = "gemini-3.1-flash-lite"
)

model = model.bind_tools(tools)


# define state
class ChatState(TypedDict):

    messages : Annotated[list[BaseMessage],add_messages]



def chat_node(state: ChatState):

    messages = state['messages']

    response = model.invoke(messages)

    return {"messages" : [response]}



# define graph
graph = StateGraph(ChatState)

# add nodes
graph.add_node("chat_node",chat_node)
graph.add_node("tools",ToolNode(tools))

# add edge
graph.add_edge(START,"chat_node")
graph.add_conditional_edges("chat_node",tools_condition)
graph.add_edge("tools","chat_node")

conn = sqlite3.connect("chatbot.db", check_same_thread=False)
checkpointer = SqliteSaver(conn=conn)

# compile graph
chatbot = graph.compile(checkpointer=checkpointer)


def retrieve_threads():
    thread_set = set()
    for checkpoint in checkpointer.list(None):
        thread_set.add(checkpoint.config["configurable"]["thread_id"]) # type: ignore
    print(thread_set)
    return list(thread_set)

# testing

# response = chatbot.invoke(
#     {
#         "messages" : [HumanMessage("what is my name?")],
#     },
#     config={
#         "configurable" : {
#             "thread_id" : '1',
#         },
#     },
# )

# print(response)


# response = chatbot.stream(
#     {
#         "messages" : [HumanMessage(content="what is the current weather of delhi?")],
#     },
#     config = {
#         "configurable" : {
#             "thread_id" : "1",
#         },
#     },
#     stream_mode="messages",
# )

# for chunk, metadata in response:
#     if (chunk.content and isinstance(chunk,AIMessageChunk)): # type: ignore
#     # if isinstance(chunk,AIMessageChunk):
#         print(chunk.content[0]["text"]) # type: ignore