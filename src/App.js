import React, { useState, useEffect, useCallback } from 'react';
import './App.css';

function App() {
  const [currentScreen, setCurrentScreen] = useState('user');
  const [message, setMessage] = useState('');
  const [properties, setProperties] = useState([]);
  const [selectedPropertyId, setSelectedPropertyId] = useState(null);
  const [chatHistory, setChatHistory] = useState([]);

  // Load properties on component mount
  useEffect(() => {
    loadProperties();
  }, []);

  const loadProperties = async () => {
    try {
      const response = await fetch('http://localhost:9001/api/properties');
      const data = await response.json();
      setProperties(data.properties || []);
    } catch (error) {
      console.error('Error loading properties:', error);
    }
  };

  const handleMessageChange = useCallback((e) => {
    console.log('Input change:', e.target.value);
    setMessage(e.target.value);
  }, []);

  const handleMessageSubmit = async (e) => {
    e.preventDefault();
    if (!message.trim()) return;

    const userMessage = message;
    setMessage('');

    // Add user message to chat
    setChatHistory(prev => [...prev, { type: 'user', content: userMessage, timestamp: new Date() }]);

    try {
      const response = await fetch('http://localhost:9001/api/message', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          content: userMessage,
          selected_property_id: selectedPropertyId
        }),
      });
      const data = await response.json();

      // Add AI response to chat
      setChatHistory(prev => [...prev, { type: 'ai', content: data.response, timestamp: new Date() }]);
    } catch (error) {
      console.error('Error:', error);
      setChatHistory(prev => [...prev, { type: 'error', content: 'エラーが発生しました。再試行してください。', timestamp: new Date() }]);
    }
  };

  const handleFileUpload = async (e) => {
    const selectedFile = e.target.files[0];
    if (!selectedFile) return;

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      const response = await fetch('http://localhost:9001/api/upload', {
        method: 'POST',
        body: formData,
      });
      const data = await response.json();

      // Reload properties from server to get the most up-to-date list
      await loadProperties();

      alert(data.message);
      e.target.value = '';
    } catch (error) {
      console.error('Error:', error);
      alert('ファイルのアップロードに失敗しました。');
    }
  };

  const handleDeleteProperty = async (propertyId, propertyName) => {
    if (!window.confirm(`「${propertyName}」を削除しますか？この操作は取り消せません。`)) {
      return;
    }

    try {
      const response = await fetch(`http://localhost:9001/api/properties/${propertyId}`, {
        method: 'DELETE',
      });

      if (response.ok) {
        // Remove from local state
        setProperties(prev => prev.filter(p => p.id !== propertyId));

        // Reset selection if deleted property was selected
        if (selectedPropertyId === propertyId) {
          setSelectedPropertyId(null);
        }

        alert('物件が削除されました。');
      } else {
        alert('削除に失敗しました。');
      }
    } catch (error) {
      console.error('Error:', error);
      alert('削除に失敗しました。');
    }
  };

  const handlePropertyClick = (propertyId) => {
    setSelectedPropertyId(propertyId);
    setCurrentScreen('user');
  };

  const renderAdminScreen = () => (
    <>
      <main className="App-main admin-main">
        <div className="admin-content">
          <h2>物件管理</h2>
          <div className="upload-section">
            <input
              type="file"
              onChange={handleFileUpload}
              className="file-input"
              id="admin-file-upload"
              accept=".txt,.pdf,.doc,.docx"
            />
            <label htmlFor="admin-file-upload" className="upload-button">
              物件ファイルをアップロード
            </label>
          </div>

          <div className="properties-list">
            <h3>管理物件一覧 ({properties.length}件)</h3>
            {properties.length === 0 ? (
              <p className="no-properties">まだ物件が登録されていません</p>
            ) : (
<div className="property-selector">
                <h4>物件をクリックしてユーザー画面へ:</h4>
                <div className="property-select-list">
                  {properties.map(property => (
                    <div
                      key={property.id}
                      className={`property-select-item ${selectedPropertyId === property.id ? 'selected' : ''}`}
                    >
                      <span
                        className="property-name"
                        onClick={() => handlePropertyClick(property.id)}
                        style={{ cursor: 'pointer' }}
                      >
                        {property.property_name || property.filename}
                      </span>
                      <button
                        className="delete-button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteProperty(property.id, property.property_name || property.filename);
                        }}
                        title="削除"
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
    </>
  );

  const renderUserScreen = () => {
    const selectedProperty = selectedPropertyId ? properties.find(p => p.id === selectedPropertyId) : null;

    return (
      <>
        <main className="App-main user-main">
          <div className="user-content">
            <h2>AI物件相談</h2>

            {!selectedProperty ? (
              <div className="no-selection">
                <p className="no-properties">物件が選択されていません。</p>
                <p>管理者画面で物件を選択してから、ユーザー画面で質問してください。</p>
              </div>
            ) : (
              <>
                <div className="chat-status">
                  <p>相談対象: 【{selectedProperty.property_name}】</p>
                </div>

                <div className="chat-history">
                  {chatHistory.length === 0 ? (
                    <div className="welcome-message">
                      <p>【{selectedProperty.property_name}】について何でもお聞きください。</p>
                    </div>
                  ) : (
                    chatHistory.map((msg, index) => (
                      <div key={index} className={`message ${msg.type}-message`}>
                        <div className="message-content">{msg.content}</div>
                        <div className="message-time">
                          {msg.timestamp.toLocaleTimeString()}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </>
            )}
          </div>
        </main>

        <footer className="App-footer">
          <div className="chat-interface">
            <form onSubmit={handleMessageSubmit} className="message-form">
              <input
                type="text"
                value={message}
                onChange={handleMessageChange}
                placeholder={
                  !selectedProperty
                    ? "まず管理者画面で物件を選択してください"
                    : `【${selectedProperty.property_name}】について質問してください...`
                }
                className="message-input"
                autoComplete="off"
                disabled={!selectedProperty}
              />
              <button type="submit" className="send-button" disabled={!selectedProperty}>送信</button>
            </form>
          </div>
        </footer>
      </>
    );
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>SumaiAgent</h1>
        <nav className="header-nav">
          <button
            className={`nav-button ${currentScreen === 'admin' ? 'active' : ''}`}
            onClick={() => setCurrentScreen('admin')}
          >
            管理者用
          </button>
          <button
            className={`nav-button ${currentScreen === 'user' ? 'active' : ''}`}
            onClick={() => setCurrentScreen('user')}
          >
            ユーザー用
          </button>
        </nav>
      </header>

      {currentScreen === 'admin' ? renderAdminScreen() : renderUserScreen()}
    </div>
  );
}

export default App;