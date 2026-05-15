from app.services.knowledge_loader import load_xlsx_to_chroma

if __name__ == "__main__":
    count = load_xlsx_to_chroma("data/data.xlsx")
    print(f"loaded docs: {count}")
